"""Exact, app-scoped descriptions of Office menus and editor tools."""
import re

from .audio_phrases import LATENCY, LATENCY_SETTINGS
from .editors import DESTINATIONS


# Each pair is a tool description and a purpose. Only an explicit "where to"
# or "how to" permits the latter, so "change the paper size" is never a route.
_ADJUST = r"(?:change|set|adjust|choose) (?:the )?"
_ORIENTATION = r"(?:page orientation|(?:portrait|landscape) (?:mode|orientation))"
_SIZE = r"(?:paper|page) (?:size|dimensions)"
_SLIDE = r"(?:slide (?:size|dimensions|aspect ratio)|(?:size|aspect ratio) of (?:the |my )?slides)"
_ROWS = r"(?:the )?(?:rows|columns|(?:first|top|header) row|first column|(?:column )?headers)"
_SHAPES = (r"shapes(?: menu| gallery)?", r"(?:add|insert|draw) (?:a shape|shapes)")
_OBJECTS = r"(?:the )?(?:selected |multiple |two )?(?:objects|shapes)(?: on (?:a|the) slide)?"
_BOARD_VIEW = r"(?:the |my )?(?:board|pcb) in (?:three dimensions|three d|3d)"


def _page_numbers(position):
    label = r"(?:a page number|page numbers?) " + position
    return label, r"(?:add|insert|put|place) " + label


def _cell_rule(style):
    return style, rf"(?:use|add|apply) {style}(?: (?:to|in) (?:the |my )?cells)?"


_KICAD = {
    "hotkeys": (r"(?:list of )?(?:keyboard shortcuts|hotkeys)|hotkey list", r"list (?:keyboard shortcuts|hotkeys)"),
    "kicadpaths": (r"(?:library |environment )?paths|path settings",
                   r"(?:configure|manage) (?:the )?(?:library |environment )?paths"),
    "blocklibs": (r"design block (?:libraries|library manager|library table)",
                  r"manage (?:my |the )?design block libraries"),
    "prefbindings": (r"(?:hotkey|keyboard shortcut|shortcut) (?:settings|preferences)",
                     r"(?:change|set|customize|assign|edit|remap) (?:(?:the|my) )?(?:keyboard shortcuts|shortcuts|hotkeys|key bindings)"),
    "prefcolors": (r"(?:color|colour) (?:scheme|settings|preferences)|colou?rs",
                   r"(?:change|choose|set|adjust|customize) (?:the )?(?:editor )?colou?r(?:s| scheme| theme)"),
    "prefgrids": (r"grid (?:spacing|size|settings|preferences)|grids",
                  r"(?:change|adjust|set|choose|edit) (?:the )?grid(?: spacing| size| settings)?"),
    "prefdisplay": (r"display (?:options|settings|preferences)", _ADJUST + r"display (?:options|settings)"),
    "preftoolbars": (r"(?:toolbars?|toolbar layout)", r"(?:change|customize|edit|rearrange) (?:the )?toolbar(?:s| layout)?"),
    "prefediting": (r"editing (?:options|preferences|settings)", _ADJUST + r"editing (?:options|preferences|settings)"),
    "prefcommon": (r"common (?:preferences|settings)", _ADJUST + r"common (?:preferences|settings)"),
    "preferences": (r"(?:application|editor) preferences", r"(?:change|adjust) (?:the )?editor preferences"),
    "page": (r"(?:page setup|page settings|sheet size)", _ADJUST + r"(?:sheet|page) size"),
}
_ROUTES = {
    "audacity": {
        "auddevice": (r"(?:audio (?:device|input|output|interface|settings)|sample rate|buffer (?:size|length)|"
                      rf"{LATENCY_SETTINGS}|audio latency|latency compensation|microphone|headphones|speakers?)",
                      rf"(?:{LATENCY}|(?:reduce|lower|adjust|change|set|fix) (?:the )?"
                      r"(?:audio latency|latency|latency compensation|buffer (?:size|length)|audio buffer(?: size)?|"
                      r"(?:project |default )?sample rate)|"
                      r"(?:pick|choose|select|set|configure|switch(?: to)?|adjust|change) (?:(?:the|my) )?"
                      r"(?:microphone|headphones|speakers?|(?:audio|recording|playback|input|output) device|"
                      r"audio (?:input|output|interface|settings)))"),
        "audplay": (r"playback (?:settings|preferences)", _ADJUST + r"playback settings"),
        "audrecord": (r"recording (?:settings|preferences)", _ADJUST + r"recording settings"),
        "audmidi": (r"midi (?:devices|settings|input|output)", _ADJUST + r"midi (?:devices?|settings|input|output)"),
        "audquality": (r"quality (?:settings|preferences)", _ADJUST + r"(?:quality settings|dithering)"),
        "audinterface": (r"(?:interface settings|theme|language)", _ADJUST + r"(?:(?:interface )?(?:theme|language))"),
        "audkeys": (r"(?:keyboard shortcuts|key bindings|hotkeys|shortcut settings)",
                    r"(?:edit|remap|set|change|customize) (?:the )?(?:keyboard shortcuts|key bindings|shortcuts|hotkeys)"),
    },
    "winword": {
        "menutopofpage": _page_numbers(r"(?:at the top(?: of (?:the|each|every) page)?|in the header)"),
        "menubottomofpage": _page_numbers(r"(?:at the bottom(?: of (?:the|each|every) page)?|in the footer)"),
        "menupagemargins": _page_numbers(r"in the (?:page )?margins"),
        "menucurrentposition": _page_numbers(r"at the current (?:cursor )?position"),
        "menuorientation": (_ORIENTATION, _ADJUST + _ORIENTATION + rf"|use {_ORIENTATION}"
                            r"|(?:switch|set the page) to (?:landscape|portrait)"),
        "menusize": (_SIZE, _ADJUST + _SIZE),
        "menumargins": (r"(?:page |document )?margins", _ADJUST + r"(?:page |document )?margins"),
        "menucolumns": (r"text columns|column layout", r"(?:split|divide|put) (?:the )?text into columns"),
        "menupagenumber": (r"page (?:numbers?|numbering)", r"(?:insert|add) (?:a page number|page numbers)|number (?:the )?pages"),
        "menutableofcontents": (r"table of contents|list of document headings",
                                r"(?:create|insert|add) (?:a |the )?table of contents"),
        "menubullets": (r"bullet points|bulleted lists?", r"(?:add|insert) bullet points|create a bulleted list"),
        "menunumbering": (r"list numbering|numbered lists?", r"(?:create|make) a numbered list"),
        "menushapes": _SHAPES,
    },
    "excel": {
        "menufreezepanes": (r"freeze panes(?: menu| options)?",
                            rf"(?:keep {_ROWS} (?:visible|fixed|pinned)|freeze {_ROWS})"
                            r"(?: (?:(?:when|while) scrolling|(?:as|when|while) i scroll)(?: down| right)?)?"),
        "menuhighlightcellsrules": (r"highlight cells rules|duplicate values", r"highlight duplicate values"),
        "menudatabars": _cell_rule(r"data bars"),
        "menucolorscales": _cell_rule(r"colou?r scales"),
        "menuiconsets": _cell_rule(r"icon sets"),
        "menuconditionalformatting": (r"conditional formatting(?: rules)?",
                                      r"(?:highlight|color|format) cells (?:based on|according to|by) (?:their )?values?"
                                      r"|(?:use|apply) conditional formatting"),
        "menuformatastable": (r"table styles|format as table menu", r"format (?:data|cells|a range) as a table"),
        "menucellstyles": (r"cell styles(?: gallery)?", r"(?:use|apply) (?:a cell style|cell styles)"),
        "menushapes": _SHAPES,
    },
    "powerpnt": {
        "menuslidesize": (_SLIDE, _ADJUST + _SLIDE + r"|(?:use|choose) widescreen slides|make slides widescreen"),
        "menulayout": (r"slide layouts?|slide placeholder (?:layout|arrangement)", _ADJUST + r"slide layout"),
        "menualign": (r"object alignment|alignment options", r"(?:align|line up) " + _OBJECTS),
        "menurotate": (r"rotation options", r"(?:rotate|flip) " + _OBJECTS),
        "menuarrange": (r"object order|arrange menu",
                        r"(?:arrange|group|reorder) (?:the )?(?:objects|shapes)|change the order of objects"),
        "menushapes": _SHAPES,
    },
    "pcbnew": {
        **_KICAD,
        "board": (r"board setup|board settings", _ADJUST + r"board settings"),
        "stats": (r"board stat(?:s|istics)|(?:number|count) of (?:pads|vias|components|footprints)"
                  r"|(?:pad|via|component|footprint) counts?|how many (?:pads|vias|components|footprints) are on (?:the|my) board",
                  r"count (?:the )?(?:pads|vias|components|footprints)(?: on (?:the|my) board)?"),
        "footprints": (r"footprint (?:libraries|library manager|library table)",
                       r"manage (?:my |the )?footprint libraries"),
        "footbrowser": (r"footprint (?:library )?browser", r"browse (?:the |my )?(?:footprints|footprint libraries)"),
        "routersettings": (r"(?:interactive )?(?:router|routing) settings", _ADJUST + r"(?:interactive )?router settings"),
        "zones": (r"zone manager|zones", r"manage (?:the )?zones"),
        "ruleeditor": (r"(?:(?:drc|design) )?rule editor", r"edit (?:the )?(?:drc|design) rules"),
        "drc": (r"design rules? (?:checker|checks|violations)|drc",
                r"check (?:the )?design rules|check (?:my|the) (?:board|pcb) for design rule violations"),
        "viewer": (r"(?:three[ -]dimensional|three d|3d) (?:board )?(?:preview|viewer|view)"
                   rf"|{_BOARD_VIEW}", r"preview " + _BOARD_VIEW),
    },
    "eeschema": {
        **_KICAD,
        "schematicsetup": (r"schematic (?:setup|settings)", _ADJUST + r"schematic settings"),
        "symbollibs": (r"symbol (?:libraries|library manager|library table)", r"manage (?:the |my )?symbol libraries"),
        "symbolbrowser": (r"symbol (?:library )?browser", r"browse (?:the |my )?(?:symbols|symbol libraries)"),
        "preffields": (r"field (?:name )?templates", r"(?:edit|change) (?:the )?field (?:name )?templates"),
        "prefsimulation": (r"simulat(?:ion|or) settings", _ADJUST + r"simulat(?:ion|or) (?:settings|preferences)"),
        "erc": (r"electrical rules? (?:checker|checks|violations)|erc",
                r"check (?:the )?electrical rules|check (?:my|the) schematic for electrical (?:errors|rule violations)"),
        "bus": (r"bus syntax(?: help)?", r"check (?:the )?bus syntax"),
        "fields": (r"symbol fields(?: table)?", r"edit (?:the )?symbol fields"),
        "simulator": (r"(?:circuit|spice) simulat(?:or|ion)", r"simulate (?:the |a )?circuit"),
    },
}
_LOOKUP = re.compile(r"^(?:(?:how|where) to )?(?:find|locate|view|see|look up) ")
_RULES = {app: tuple((key, re.compile(label), re.compile(action)) for key, (label, action) in rules.items())
          for app, rules in _ROUTES.items()}


def match(app, phrase):
    """Return one existing destination for a normalized public phrase, or abstain."""
    if (type(app) is not str or app not in _RULES or type(phrase) is not str
            or not 2 <= len(phrase) <= 140 or not re.fullmatch(r"[a-z3]+(?:[ -][a-z3]+){0,19}", phrase)):
        return None
    name = _LOOKUP.sub("", phrase).removeprefix("the ")
    purpose = phrase.partition(" to ")[2] if phrase.startswith(("where to ", "how to ")) else ""
    hits = [key for key, label, action in _RULES[app]
            if label.fullmatch(name) or (purpose and action.fullmatch(purpose))]
    if len(hits) == 1 and hits[0] in DESTINATIONS[app]:
        return hits[0]
