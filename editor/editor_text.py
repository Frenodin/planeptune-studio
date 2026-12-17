import os


def tr(ru, en):
    return en if os.environ.get("SVS_EDITOR_LANG") == "en" else ru
