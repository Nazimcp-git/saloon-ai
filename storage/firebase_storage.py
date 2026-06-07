"""
Firebase Storage Module (Optional)
====================================
Cloud storage integration using Firebase Realtime Database.
Only active when config.FIREBASE_ENABLED is True.

This module has NO hard dependency on firebase-admin.
If the package is not installed, it logs a warning and
all methods become no-ops.

Usage:
    storage = FirebaseStorage()
    if storage.is_available():
        storage.save_count(entries=5, exits=2)
"""

import logging
from datetime import datetime

import config

logger = logging.getLogger(__name__)

# ── Conditional Firebase import ──
_firebase_available = False
_db = None

if config.FIREBASE_ENABLED:
    try:
        import firebase_admin
        from firebase_admin import credentials, db

        # Initialize Firebase app (only once)
        if not firebase_admin._apps:
            cred = credentials.Certificate(config.FIREBASE_KEY_PATH)
            db_url = getattr(config, "FIREBASE_DATABASE_URL", "")
            if not db_url:
                raise ValueError("FIREBASE_DATABASE_URL is not configured in config.py")
            firebase_admin.initialize_app(cred, {
                'databaseURL': db_url
            })

        _firebase_available = True
        logger.info("Firebase Realtime Database initialized successfully.")

    except ImportError:
        logger.warning(
            "firebase-admin package not installed. "
            "Install it with: pip install firebase-admin"
        )
    except Exception as e:
        logger.warning(f"Firebase initialization failed: {e}")


class FirebaseStorage:
    """
    Firebase Realtime Database storage for count data.
    
    Gracefully handles missing firebase-admin package.
    Interface matches LocalStorage for interchangeability.
    """

    def __init__(self, collection=None):
        """
        Initialize Firebase storage.

        Args:
            collection (str, optional): Database path prefix.
                Defaults to config.FIREBASE_COLLECTION.
        """
        self.collection = collection or config.FIREBASE_COLLECTION
        self._available = _firebase_available

        if self._available:
            from firebase_admin import db
            self._db = db
            logger.info(f"Firebase Realtime Database ready: path=/{self.collection}")
        else:
            logger.info("Firebase Realtime Database unavailable — operating as no-op.")

    def is_available(self):
        """Check if Firebase is properly configured and available."""
        return self._available

    def save_count(self, entries, exits, timestamp=None, chair_count=0, total_customers=0):
        """
        Save a count record to Firebase Realtime Database.

        Args:
            entries (int): Total entry count.
            exits (int): Total exit count.
            timestamp (str, optional): ISO timestamp. Defaults to now.
            chair_count (int, optional): Count of customers from chairs.
            total_customers (int, optional): Total combined customers.
        """
        if not self._available:
            return

        if timestamp is None:
            now = datetime.now()
            timestamp = now.isoformat()
        else:
            try:
                now = datetime.fromisoformat(timestamp)
            except Exception:
                now = datetime.now()

        date_str = now.strftime("%Y-%m-%d")
        doc_key = now.strftime("%Y-%m-%d_%H:%M:%S")

        record = {
            "timestamp": timestamp,
            "date": date_str,
            "entries": entries,
            "exits": exits,
            "in_store": max(0, entries - exits),
            "chair_count": chair_count,
            "total_customers": total_customers if total_customers else entries + chair_count,
        }

        try:
            # Save detail record with a custom sortable document ID
            ref = self._db.reference(f"{self.collection}/{doc_key}")
            ref.set(record)
            if config.VERBOSE:
                logger.debug(f"Firebase RTDB: saved record {record}")
            
            # Save/update hourly aggregate rollup
            self.save_hourly_aggregate(entries, exits, timestamp, chair_count, total_customers)

        except Exception as e:
            logger.error(f"Firebase RTDB save failed: {e}")

    def save_hourly_aggregate(self, entries, exits, timestamp, chair_count=0, total_customers=0):
        """
        Updates the hourly rollup document for the day in the 'salon_daily' node.
        """
        if not self._available:
            return

        try:
            now = datetime.fromisoformat(timestamp)
        except Exception:
            now = datetime.now()

        date_str = now.strftime("%Y-%m-%d")
        hour = now.hour

        try:
            ref = self._db.reference(f"salon_daily/{date_str}")
            data = ref.get()

            if data:
                hourly_entries = data.get("hourly_entries", [0] * 24)
                hourly_exits = data.get("hourly_exits", [0] * 24)
            else:
                hourly_entries = [0] * 24
                hourly_exits = [0] * 24

            # Update the entry/exit values for this hour if the new values are higher
            hourly_entries[hour] = max(hourly_entries[hour], entries)
            hourly_exits[hour] = max(hourly_exits[hour], exits)

            daily_data = {
                "date": date_str,
                "last_updated": timestamp,
                "entries": entries,
                "exits": exits,
                "in_store": max(0, entries - exits),
                "chair_count": chair_count,
                "total_customers": total_customers if total_customers else entries + chair_count,
                "hourly_entries": hourly_entries,
                "hourly_exits": hourly_exits,
            }

            ref.update(daily_data)
            if config.VERBOSE:
                logger.debug(f"Firebase RTDB: updated salon_daily document {date_str}")
        except Exception as e:
            logger.error(f"Firebase RTDB daily aggregate update failed: {e}")

    def get_today_counts(self):
        """
        Get all count records for today from Firebase Realtime Database.

        Returns:
            dict: {"date": str, "records": list[dict]}
        """
        if not self._available:
            return {"date": datetime.now().strftime("%Y-%m-%d"), "records": []}

        date_str = datetime.now().strftime("%Y-%m-%d")

        try:
            ref = self._db.reference(self.collection)
            results = ref.order_by_child("date").equal_to(date_str).get()
            
            records = []
            if results:
                records = list(results.values())
                records.sort(key=lambda r: r.get("timestamp", ""))
            return {"date": date_str, "records": records}

        except Exception as e:
            logger.error(f"Firebase RTDB query failed: {e}")
            return {"date": date_str, "records": []}

    def get_hourly_data(self, date_str=None):
        """
        Aggregate counts by hour from Firebase Realtime Database.

        Returns:
            dict: {"hours": [0-23], "entries": [counts], "exits": [counts]}
        """
        if not self._available:
            return {"hours": list(range(24)), "entries": [0]*24, "exits": [0]*24}

        if date_str is None:
            date_str = datetime.now().strftime("%Y-%m-%d")

        # Attempt to read pre-aggregated rollup first
        try:
            ref = self._db.reference(f"salon_daily/{date_str}")
            data = ref.get()
            if data:
                return {
                    "hours": list(range(24)),
                    "entries": data.get("hourly_entries", [0] * 24),
                    "exits": data.get("hourly_exits", [0] * 24),
                }
        except Exception as e:
            logger.warning(f"Failed to read from salon_daily RTDB: {e}. Falling back to detail queries.")

        # Fallback to scanning details
        try:
            ref = self._db.reference(self.collection)
            results = ref.order_by_child("date").equal_to(date_str).get()

            hourly_entries = [0] * 24
            hourly_exits = [0] * 24

            if results:
                for record in results.values():
                    try:
                        ts = datetime.fromisoformat(record["timestamp"])
                        hour = ts.hour
                        hourly_entries[hour] = max(
                            hourly_entries[hour], record.get("entries", 0)
                        )
                        hourly_exits[hour] = max(
                            hourly_exits[hour], record.get("exits", 0)
                        )
                    except (ValueError, KeyError):
                        continue

            return {
                "hours": list(range(24)),
                "entries": hourly_entries,
                "exits": hourly_exits,
            }

        except Exception as e:
            logger.error(f"Firebase RTDB hourly query failed: {e}")
            return {"hours": list(range(24)), "entries": [0]*24, "exits": [0]*24}

    def get_total_today(self):
        """Get total entries today from Firebase Realtime Database."""
        if self._available:
            try:
                date_str = datetime.now().strftime("%Y-%m-%d")
                ref = self._db.reference(f"salon_daily/{date_str}")
                data = ref.get()
                if data:
                    return data.get("total_customers", 0)
            except Exception:
                pass

        data = self.get_today_counts()
        if data["records"]:
            latest_rec = data["records"][-1]
            return latest_rec.get("total_customers", latest_rec.get("entries", 0))
        return 0
