"""
Multi-Line Crossing Counter Module
=====================================
Counts persons entering/exiting by detecting when tracked
centroids cross configurable horizontal or vertical lines.

Supports multiple counting lines, each with its own name,
orientation, direction, and independent counters.

Usage:
    counter = LineCrossingCounter(frame_height=480, frame_width=640)
    counter.load_lines(lines_config)
    entries, exits = counter.update(tracked_objects)
"""

import os
import json
import logging
import time

import config

logger = logging.getLogger(__name__)


class LineCrossingCounter:
    """
    Counts entries and exits based on multi-line crossing detection (horizontal and vertical).

    Each configured line independently tracks crossings.
    Aggregate counts are the sum across all enabled lines.
    """

    def __init__(self, frame_height=480, frame_width=640):
        """
        Initialize the counter.

        Args:
            frame_height (int): Height of the video frame in pixels.
            frame_width (int): Width of the video frame in pixels.
        """
        self.frame_height = frame_height
        self.frame_width = frame_width

        # Lines configuration: list of line dicts
        self._lines = []

        # Per-line state: {line_id: {entry_count, exit_count, ...}}
        self._line_states = {}

        # Previous centroid positions: {object_id: (previous_cx, previous_cy)}
        self._previous_positions = {}

        # Set of (object_id, line_id) pairs that have already been counted
        self._counted_pairs = set()

        # Timestamp of last count event
        self._last_event_time = None

        # Load lines from config file
        self._load_from_config()

        logger.info(
            f"Counter initialized: dimensions={frame_width}x{frame_height}, "
            f"lines={len(self._lines)}"
        )

    def _load_from_config(self):
        """Load counting lines from the JSON config file."""
        lines_path = getattr(config, "COUNTING_LINES_PATH", None)
        if lines_path and os.path.exists(lines_path):
            try:
                with open(lines_path, "r") as f:
                    self._lines = json.load(f)
                self._init_line_states()
                logger.info(f"Loaded {len(self._lines)} counting lines from {lines_path}")
                return
            except Exception as e:
                logger.warning(f"Failed to load counting lines: {e}")

        # Fallback: create a single line from legacy config
        self._lines = [{
            "id": 1,
            "name": "Main Entrance",
            "orientation": "horizontal",
            "y_position": getattr(config, "LINE_POSITION", 0.5),
            "direction": getattr(config, "DIRECTION_MODE", "both"),
            "color": "#f59e0b",
            "movement_threshold": getattr(config, "MIN_MOVEMENT_THRESHOLD",
                                          getattr(config, "DEFAULT_MOVEMENT_THRESHOLD", 20)),
            "enabled": True
        }]
        self._init_line_states()

    def _init_line_states(self):
        """Initialize per-line tracking state."""
        self._line_states = {}
        for line in self._lines:
            orientation = line.get("orientation", "horizontal")
            buffer = line.get("movement_threshold",
                              getattr(config, "DEFAULT_MOVEMENT_THRESHOLD", 20))
            if orientation == "horizontal":
                line_y = int(self.frame_height * line.get("y_position", 0.5))
                self._line_states[line["id"]] = {
                    "orientation": "horizontal",
                    "line_y": line_y,
                    "buffer": buffer,
                    "entry_count": 0,
                    "exit_count": 0
                }
            else:
                # vertical
                line_x = int(self.frame_width * line.get("x_position", 0.5))
                self._line_states[line["id"]] = {
                    "orientation": "vertical",
                    "line_x": line_x,
                    "buffer": buffer,
                    "entry_count": 0,
                    "exit_count": 0
                }

    def load_lines(self, lines_config):
        """
        Load a new set of counting lines.

        Args:
            lines_config: List of line configuration dicts.
        """
        # Preserve existing counts if line IDs match
        old_counts = {}
        for lid, state in self._line_states.items():
            old_counts[lid] = (state["entry_count"], state["exit_count"])

        self._lines = lines_config
        self._init_line_states()

        # Restore counts for lines that still exist
        for lid, (entries, exits) in old_counts.items():
            if lid in self._line_states:
                self._line_states[lid]["entry_count"] = entries
                self._line_states[lid]["exit_count"] = exits

        logger.info(f"Reloaded {len(self._lines)} counting lines.")

    def update(self, tracked_objects):
        """
        Check for line crossings and update counts.

        Args:
            tracked_objects (dict): {object_id: (cx, cy)} from the tracker.

        Returns:
            tuple: (total_entries, total_exits) cumulative counts.
        """
        current_ids = set(tracked_objects.keys())

        for object_id, (cx, cy) in tracked_objects.items():
            if object_id not in self._previous_positions:
                # First sighting — just record position
                self._previous_positions[object_id] = (cx, cy)
                continue

            prev_cx, prev_cy = self._previous_positions[object_id]

            # Check each enabled line
            for line in self._lines:
                if not line.get("enabled", True):
                    continue

                line_id = line["id"]
                state = self._line_states[line_id]
                orientation = state["orientation"]
                buffer = state["buffer"]
                direction = line.get("direction", "both")

                # Skip if already counted for this line
                if (object_id, line_id) in self._counted_pairs:
                    continue

                crossed = False
                is_entry = False

                if orientation == "horizontal":
                    line_y = state["line_y"]
                    # Top to bottom movement (entry)
                    if prev_cy < line_y - buffer and cy > line_y + buffer:
                        if direction in ["entry", "both"]:
                            crossed = True
                            is_entry = True

                    # Bottom to top movement (exit)
                    elif prev_cy > line_y + buffer and cy < line_y - buffer:
                        if direction in ["exit", "both"]:
                            crossed = True
                            is_entry = False
                else:
                    # Vertical orientation
                    line_x = state["line_x"]
                    # Left to right movement (entry)
                    if prev_cx < line_x - buffer and cx > line_x + buffer:
                        if direction in ["entry", "both"]:
                            crossed = True
                            is_entry = True

                    # Right to left movement (exit)
                    elif prev_cx > line_x + buffer and cx < line_x - buffer:
                        if direction in ["exit", "both"]:
                            crossed = True
                            is_entry = False

                if crossed:
                    if is_entry:
                        state["entry_count"] += 1
                        logger.info(
                            f"ENTRY on '{line.get('name', line_id)}': "
                            f"ID={object_id}, total={state['entry_count']}"
                        )
                    else:
                        state["exit_count"] += 1
                        logger.info(
                            f"EXIT on '{line.get('name', line_id)}': "
                            f"ID={object_id}, total={state['exit_count']}"
                        )

                    self._counted_pairs.add((object_id, line_id))
                    self._last_event_time = time.time()

            # Update previous position
            self._previous_positions[object_id] = (cx, cy)

        # ── Cleanup: remove stale IDs ──
        stale_ids = set(self._previous_positions.keys()) - current_ids
        for stale_id in stale_ids:
            del self._previous_positions[stale_id]
            # Remove all counted pairs for this ID so it can be re-counted
            self._counted_pairs = {
                (oid, lid) for oid, lid in self._counted_pairs
                if oid != stale_id
            }

        total_entries, total_exits = self._aggregate_counts()
        return total_entries, total_exits

    def _aggregate_counts(self):
        """Sum counts across all lines."""
        total_entries = sum(s["entry_count"] for s in self._line_states.values())
        total_exits = sum(s["exit_count"] for s in self._line_states.values())
        return total_entries, total_exits

    def get_counts(self):
        """
        Get current cumulative counts (aggregate of all lines).

        Returns:
            dict: {"entered": int, "exited": int, "inside": int}
        """
        total_entries, total_exits = self._aggregate_counts()
        return {
            "entered": total_entries,
            "exited": total_exits,
            "inside": max(0, total_entries - total_exits),
        }

    def get_per_line_counts(self):
        """
        Get counts broken down by line.

        Returns:
            dict: {line_id: {"name": str, "entered": int, "exited": int}}
        """
        result = {}
        for line in self._lines:
            lid = line["id"]
            state = self._line_states.get(lid, {})
            result[lid] = {
                "name": line.get("name", f"Line {lid}"),
                "entered": state.get("entry_count", 0),
                "exited": state.get("exit_count", 0),
            }
        return result

    def get_lines(self):
        """
        Return the list of counting line configurations.

        Each line dict includes resolved pixel coordinate positions.
        """
        lines_with_coords = []
        for line in self._lines:
            line_copy = dict(line)
            state = self._line_states.get(line["id"], {})
            if state.get("orientation") == "horizontal":
                line_copy["line_y_pixels"] = state.get("line_y", 0)
            else:
                line_copy["line_x_pixels"] = state.get("line_x", 0)
            lines_with_coords.append(line_copy)
        return lines_with_coords

    def get_line_y(self):
        """
        Legacy compatibility: return the Y pixel coordinate of the first horizontal line.
        """
        for line in self._lines:
            if line.get("orientation", "horizontal") == "horizontal":
                first_id = line["id"]
                return self._line_states.get(first_id, {}).get("line_y", 0)
        return int(self.frame_height * 0.5)

    def reset(self):
        """Reset all counts and tracked positions."""
        for state in self._line_states.values():
            state["entry_count"] = 0
            state["exit_count"] = 0
        self._previous_positions.clear()
        self._counted_pairs.clear()
        self._last_event_time = None
        logger.info("Counter reset (all lines).")

    def update_frame_dimensions(self, new_width, new_height):
        """Recalculate line positions for new frame dimensions."""
        self.frame_width = new_width
        self.frame_height = new_height
        for line in self._lines:
            lid = line["id"]
            if lid in self._line_states:
                orientation = line.get("orientation", "horizontal")
                if orientation == "horizontal":
                    self._line_states[lid]["line_y"] = int(
                        new_height * line.get("y_position", 0.5)
                    )
                else:
                    self._line_states[lid]["line_x"] = int(
                        new_width * line.get("x_position", 0.5)
                    )
        logger.info(f"Line positions updated for dimensions={new_width}x{new_height}")

    def update_frame_height(self, new_height):
        """Legacy compatibility method."""
        self.update_frame_dimensions(self.frame_width, new_height)

    def add_line(self, name, position, orientation="horizontal", direction="both",
                 movement_threshold=20):
        """
        Add a new counting line programmatically.

        Args:
            name: Line name.
            position: Fractional position (0.0 – 1.0) along orientation axis.
            orientation: "horizontal" or "vertical".
            direction: "entry", "exit", or "both".
            movement_threshold: Pixel buffer for crossing detection.

        Returns:
            int: The new line's ID.
        """
        new_id = 1
        if self._lines:
            new_id = max(l["id"] for l in self._lines) + 1

        line = {
            "id": new_id,
            "name": name,
            "orientation": orientation,
            "direction": direction,
            "color": "#f59e0b",
            "movement_threshold": movement_threshold,
            "enabled": True,
        }
        if orientation == "horizontal":
            line["y_position"] = position
        else:
            line["x_position"] = position

        self._lines.append(line)
        
        if orientation == "horizontal":
            self._line_states[new_id] = {
                "orientation": orientation,
                "entry_count": 0,
                "exit_count": 0,
                "line_y": int(self.frame_height * position),
                "buffer": movement_threshold,
            }
        else:
            self._line_states[new_id] = {
                "orientation": orientation,
                "entry_count": 0,
                "exit_count": 0,
                "line_x": int(self.frame_width * position),
                "buffer": movement_threshold,
            }

        logger.info(f"Added {orientation} counting line: {name} at {position:.0%}")
        return new_id

    def remove_line(self, line_id):
        """Remove a counting line by ID."""
        self._lines = [l for l in self._lines if l["id"] != line_id]
        self._line_states.pop(line_id, None)
        self._counted_pairs = {
            (oid, lid) for oid, lid in self._counted_pairs
            if lid != line_id
        }
        logger.info(f"Removed counting line ID={line_id}")
