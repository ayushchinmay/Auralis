"""Audio navigation phrases shared by app-specific and picked settings routes."""

# Only match the whole purpose of a navigation question. Bare latency can
# describe network, video, MIDI or another unrelated setting.
LATENCY_SETTINGS = r"(?:(?:audio|sound)|(?:audio )?(?:recording|playback|monitoring)) latency settings"
LATENCY = (
    r"(?:reduce|lower|decrease|adjust) (?:my |the )?"
    r"(?:(?:audio |sound )?latency (?:for (?:my |the )?(?:audio recordings?|audio playback|recording audio)"
    r"|(?:when|while) recording audio|during (?:audio recording|audio playback))"
    r"|(?:audio|sound) latency(?: (?:when|while) recording)?"
    r"|(?:audio )?(?:recording|playback|monitoring) latency)"
)
