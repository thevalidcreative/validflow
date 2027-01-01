"""File kinds, decided by extension."""

KINDS: dict[str, tuple[str, ...]] = {
    "image": ("jpg", "jpeg", "png", "gif", "webp", "heic", "heif", "bmp", "tif", "tiff", "svg",
              "avif", "raw", "cr2", "nef", "arw", "dng", "psd", "ico"),
    "video": ("mp4", "mov", "mkv", "avi", "webm", "m4v", "wmv", "flv", "mpg", "mpeg", "3gp"),
    "audio": ("mp3", "wav", "flac", "m4a", "aac", "ogg", "opus", "wma", "aiff", "mid", "midi"),
    "document": ("pdf", "doc", "docx", "odt", "rtf", "txt", "md", "pages", "epub", "mobi", "tex"),
    "spreadsheet": ("xls", "xlsx", "ods", "csv", "tsv", "numbers"),
    "presentation": ("ppt", "pptx", "odp", "key"),
    "archive": ("zip", "rar", "7z", "tar", "gz", "bz2", "xz", "zst", "tgz"),
    "installer": ("exe", "msi", "dmg", "pkg", "deb", "rpm", "appimage", "apk", "msix", "iso"),
    "code": ("py", "js", "ts", "tsx", "jsx", "html", "css", "json", "xml", "yaml", "yml", "java",
             "c", "cpp", "h", "rs", "go", "rb", "php", "sh", "sql", "ipynb"),
    "font": ("ttf", "otf", "woff", "woff2"),
}  # fmt: skip

_BY_EXTENSION = {ext: kind for kind, exts in KINDS.items() for ext in exts}


def kind_of(extension: str) -> str:
    return _BY_EXTENSION.get(extension.lower().lstrip("."), "other")
