"""The style of the figures."""

CB_PALETTE = [
    "#000000",  # Black
    "#E69F00",  # Orange
    "#56B4E9",  # Sky Blue
    "#009E73",  # Bluish Green
    "#0072B2",  # Blue
    "#D55E00",  # Vermillion
    "#CC79A7",  # Reddish Purple
    "#F0E442",  # Yellow
]
PALETTE_2 = ["#0077BB", "#33BBEE", "#009988", "#EE7733", "#CC3311", "#EE3377", "#BBBBBB"]
SCATTER_SHAPES = ["o", "s", "^", "*", "v", "d", "x", "p", "<", ">"]
LINESTYLES = ["-", "--", "-.", ":"]

BASE_STYLE = "seaborn-v0_8-colorblind"


def rc_for(fig_opts):
    """rcParams for one render. Font sizes come from the layout's figure options."""
    fs = fig_opts.get("font_size", 15)
    return {
        "font.size": fs,
        "font.family": "STIXGeneral",
        "mathtext.fontset": "stix",
        "xtick.labelsize": fig_opts.get("tick_size", 12),
        "ytick.labelsize": fig_opts.get("tick_size", 12),
        "axes.labelsize": fig_opts.get("label_size", 18),
        "legend.fontsize": fig_opts.get("legend", {}).get("fontsize", 14),
        "figure.autolayout": False,
        "pdf.fonttype": 42,          # embed TrueType: text stays selectable/editable in the PDF
        "ps.fonttype": 42,
        "svg.fonttype": "path",      # SVG text as paths: looks identical everywhere
        "axes.grid": False,
    }
