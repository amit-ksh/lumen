"""Compatibility exports; implementation lives in mediguard_runtime."""

from mediguard_runtime.private_files import (
    MAX_BUNDLE_BYTES as MAX_BUNDLE_BYTES,
)
from mediguard_runtime.private_files import (
    PrivateFileError as PrivateFileError,
)
from mediguard_runtime.private_files import (
    _no_link as _no_link,
)
from mediguard_runtime.private_files import (
    ensure_private_directory as ensure_private_directory,
)
from mediguard_runtime.private_files import (
    read_private as read_private,
)
from mediguard_runtime.private_files import (
    verify_private_file as verify_private_file,
)
from mediguard_runtime.private_files import (
    write_private_once as write_private_once,
)
