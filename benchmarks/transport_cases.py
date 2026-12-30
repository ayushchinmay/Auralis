"""Second synthetic editing toolbar, authored after the 0.71.1 wheel was built."""

LABELS = {"transport": (
    "Marker List", "Marker Lock", "Region Editor", "Region End", "Tempo Map", "Time Display",
    "Pitch Correction", "Clip Inspector", "Cycle Range", "Cycle Recording", "Loop Playback",
    "Save Session", "Normalize Peak Level", "Normalize Peak Loudness", "Show Timeline",
    "Sample Browser", "Create Playlist", "Record", "Open", "Zoom Selection",
    "Audio Routing", "Automation Read", "Snap to Grid", "Show Markers",
)}
ROLES = {"transport": ("button",) * 22 + ("checkbox",) * 2}
CASES = {"transport": (
    ("exact", "Marker List button", "Marker List"),
    ("exact", "Record button", "Record"),
    ("prefix", "pit cor button", "Pitch Correction"),
    ("prefix", "mar lis button", "Marker List"),
    ("prefix", "nor pea lev button", "Normalize Peak Level"),
    ("prefix", "cli ins button", "Clip Inspector"),
    ("prefix", "aut rea button", "Automation Read"),
    ("prefix", "sam bro button", "Sample Browser"),
    ("initials", "TM button", "Tempo Map"),
    ("initials", "TD button", "Time Display"),
    ("initials", "LP button", "Loop Playback"),
    ("initials", "ZS button", "Zoom Selection"),
    ("property", "snap to the grid", "Snap to Grid"),
    ("duplicate", "RE button", None),
    ("duplicate", "ML button", None),
    ("duplicate", "AR button", None),
    ("duplicate", "CR button", None),
    ("duplicate", "nor pea button", None),
    ("missing", "grid settings button", None),
    ("missing", "time display settings button", None),
    ("missing", "configure recording preferences", None),
    ("missing", "reverse this audio", None),
    ("missing", "freeze the track", None),
    ("role", "show mar button", None),
    ("role", "TM checkbox", None),
    ("literal", '"pit cor" button', None),
    ("literal", '"LP" button', None),
)}
