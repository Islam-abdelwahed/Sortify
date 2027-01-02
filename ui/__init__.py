"""The shared interface kit. Pages write `import ui` and use `ui.card(...)`, `ui.PhotoGrid(...)`:
every control is built once in one of the modules here and is the same on every page.

  ui.store       what is remembered between runs (call it as ui.store.save_setting)
  ui.theme       colours, icons and the style sheet (the theme in use is ui.theme.mode)
  ui.controls    buttons, cards, questions, steps, fields
  ui.photo_grid  the picture grid and the file actions of its menu
  ui.task        work off the interface's thread
"""
from ui import controls, photo_grid, store, task, theme  # noqa: F401
from ui.theme import (  # noqa: F401
    ICON_BACKUP, ICON_CLEAN, ICON_FACES, ICON_FIND, ICON_FOLDER, ICON_FONTS, ICON_HOME, ICON_KEY,
    ICON_MOON, ICON_PEOPLE, ICON_PHONE, ICON_PHOTO, ICON_SEARCH, ICON_SETTINGS, ICON_SORT, ICON_SUN,
    ICON_TRASH, THEMES, apply_theme, c, glyph_icon,
)
from ui.controls import (  # noqa: F401
    Choice, FieldError, Ring, Segmented, SplitButton, Steps, Toggle, bottom_row, browse, card,
    ask_clash, cell_button, explain,
    folder_or_fail, header, kind, label, menu, page_layout, remember_split, row_label, search_field,
    show_failure, steady_footer, sub, tidy_spins,
)
from ui.photo_grid import (  # noqa: F401
    can_delete, delete_files, set_delete_handler, set_thumb_source,
    GAP, HintList, KEEP_PICTURES, PHOTO_MIME, PhotoGrid, SelectionCount, ThumbLoader,
    dragged_photos, file_menu, selectable, files_to_clipboard, open_file, open_with,
    paths_to_clipboard, show_in_folder, thumb_loader, thumb_slider,
)
from ui.task import Task  # noqa: F401
