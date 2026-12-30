#! /usr/bin/env python3
# pylint: disable=too-many-lines,line-too-long,too-many-branches,too-many-statements,too-many-public-methods,too-many-nested-blocks,too-many-locals,too-many-return-statements,too-many-instance-attributes,too-few-public-methods,too-many-arguments,too-many-positional-arguments,multiple-statements
# pylint: disable=missing-function-docstring,missing-class-docstring,consider-using-f-string,consider-using-ternary,import-outside-toplevel
# pylint: disable=no-else-return,no-else-break,unspecified-encoding,unnecessary-lambda,unnecessary-comprehension,use-yield-from,superfluous-parens
# pylint: disable=fixme,redefined-argument-from-local,chained-comparison,consider-using-in,consider-using-with.consider-using-min-builtin,consider-using-max-builtin,consider-using-get
# pylint: disable=invalid-name,redefined-outer-name,possibly-unused-variable,unnecessary-negation,unused-argument,consider-using-dict-items,consider-using-enumerate
# pylint: disable=unused-variable,protected-access
""" run 'systemctl start' and other systemctl commands based on available *.service descriptions without a systemd daemon running in the system """
from typing import Callable, Dict, Iterator, Iterable, List, NoReturn, Optional, TextIO, Tuple, Type, Union, Match, NamedTuple
import threading
import grp
import pwd
import select
import fcntl
import string
import datetime
import socket
import time
import signal
import sys
import os
import glob
import errno
import collections
import shlex
import fnmatch
import re
from types import TracebackType

__copyright__: str = "(C) 2016-2026 Guido U. Draheim, licensed under the EUPL"
__version__: str = "1.7.1522"

import logging
logg: logging.Logger = logging.getLogger("systemctl")
TRACE = (logging.DEBUG + logging.NOTSET) // 2
HINT = (logging.DEBUG + logging.INFO) // 2
NOTE = (logging.WARNING + logging.INFO) // 2
DONE = (logging.WARNING + logging.ERROR) // 2
logging.addLevelName(TRACE, "TRACE")
logging.addLevelName(HINT, "HINT")
logging.addLevelName(NOTE, "NOTE")
logging.addLevelName(DONE, "DONE")

NEVER = False
TRUE = True
NIX = ""
ALL = "*"
DEBUG_AFTER: int = logging.NOTSET
DEBUG_STATUS: int = logging.NOTSET
DEBUG_BOOTTIME: int = TRACE
DEBUG_INITLOOP: int = logging.NOTSET
DEBUG_KILLALL: int = logging.NOTSET
DEBUG_FLOCK: int = logging.NOTSET
DEBUG_EXPAND: int = logging.NOTSET
INFO_EXPAND: int = logging.INFO
DEBUG_RESULT: int = logging.NOTSET
TRACE_RESULT: int = logging.NOTSET
DEBUG_TARGET_LIST: int = logging.NOTSET
TestListen = False
TestAccept = False

NOT_A_PROBLEM: int = 0   # FOUND_OK
NOT_OK: int = 1          # FOUND_ERROR
NOT_ACTIVE: int = 2      # FOUND_INACTIVE
NOT_FOUND: int = 4       # FOUND_UNKNOWN

# defaults for options
_extra_vars: List[str] = []
_force: bool = False
_full: bool = False
_log_lines = 0
_no_pager = False
_now: int = 0
_no_reload = False
_no_legend: bool = False
_no_ask_password: bool = False
_preset_mode: str = "all"
_quiet: bool = False
_root: str = NIX
_show_all: int = 0
_show_value: bool = False
_user_mode: bool = False
_only_what: List[str] = []
_only_type: List[str] = []
_only_state: List[str] = []
_only_property: List[str] = []
LOG_BUFSIZE = 8192
FORCE_IPV4 = False
FORCE_IPV6 = False
INIT_MODE = 0
EXIT_MODE = 0
EXIT_NO_PROCS_LEFT = 1
EXIT_NO_SERVICES_LEFT = 2

# common default paths
_system_folders: List[str] = [
    "/etc/systemd/system",
    "/run/systemd/system",
    "/var/run/systemd/system",
    "/usr/local/lib/systemd/system",
    "/usr/lib/systemd/system",
    "/lib/systemd/system",
]
_user_folders: List[str] = [
    "{XDG_CONFIG_HOME}/systemd/user",
    "/etc/systemd/user",
    "{XDG_RUNTIME_DIR}/systemd/user",
    "/run/systemd/user",
    "/var/run/systemd/user",
    "{XDG_DATA_HOME}/systemd/user",
    "/usr/local/lib/systemd/user",
    "/usr/lib/systemd/user",
    "/lib/systemd/user",
]
_init_folders = [
    "/etc/init.d",
    "/run/init.d",
    "/var/run/init.d",
]
_preset_folders: List[str] = [
    "/etc/systemd/system-preset",
    "/run/systemd/system-preset",
    "/var/run/systemd/system-preset",
    "/usr/local/lib/systemd/system-preset",
    "/usr/lib/systemd/system-preset",
    "/lib/systemd/system-preset",
]

_systemctl_folders: List[str] = [
    "/etc/systemctl",
    "/run/systemctl",
    "/var/run/systemctl",
    "/usr/local/lib/systemclt",
    "/usr/lib/systemctl",
    "/lib/systemctl",
]

_fixed_always_preset = """
# system
masked network*
masked dbus*
masked systemd-*
masked kdump*
masked kmod*
# services
masked purge-kernels.service
masked after-local.service
masked dm-event.*
# targets
masked remote-fs.target
"""

_fixed_default_preset = """
# centos
masked netconsole*
masked console-setup.*
# opensuse"
masked raw
masked pppoe
masked *.local
masked boot.*
masked rpmconf*
masked postfix*
# ubuntu
masked network*
masked umount*
masked ondemand
masked *.local
disable e2scrub_reap
"""

_fixed_preset_configs: Dict[str, str] = {"always.preset": _fixed_always_preset, "default.preset": _fixed_default_preset}

# standard paths
_dev_null = "/dev/null"
_dev_zero = "/dev/zero"
_etc_hosts = "/etc/hosts"
_rc3_boot_folder = "/etc/rc3.d"
_rc3_init_folder = "/etc/init.d/rc3.d"
_rc5_boot_folder = "/etc/rc5.d"
_rc5_init_folder = "/etc/init.d/rc5.d"
_proc_pid_stat = "/proc/{pid}/stat"
_proc_pid_status = "/proc/{pid}/status"
_proc_pid_cmdline= "/proc/{pid}/cmdline"
_proc_pid_dir = "/proc"
_proc_sys_uptime = "/proc/uptime"
_proc_sys_stat = "/proc/stat"

# default values
SystemCompatibilityVersion: int = 219
SysInitTarget: str = "sysinit.target"
SysInitWait: int = 5 # max for target
MinimumYield: float = 0.5
MinimumTimeoutStartSec: int = 4
MinimumTimeoutStopSec: int = 4
DefaultTimeoutStartSec: int = 90   # official value
DefaultTimeoutStopSec: int = 90    # official value
DefaultTimeoutAbortSec: int = 3600 # officially it none (usually larget than StopSec)
DefaultMaximumTimeout: int = 200   # overrides all other
DefaultRestartSec: float = 0.1       # official value of 100ms
DefaultStartLimitIntervalSec: int = 10 # official value
DefaultStartLimitBurst: int = 5        # official value
InitLoopSleep: int = 5
MaxLockWait: int = 0 # equals DefaultMaximumTimeout
DefaultPath: str = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ResetLocale: List[str] = ["LANG", "LANGUAGE", "LC_CTYPE", "LC_NUMERIC", "LC_TIME", "LC_COLLATE", "LC_MONETARY",
                          "LC_MESSAGES", "LC_PAPER", "LC_NAME", "LC_ADDRESS", "LC_TELEPHONE", "LC_MEASUREMENT",
                          "LC_IDENTIFICATION", "LC_ALL"]
LocaleConf="/etc/locale.conf"
DefaultListenBacklog=2

# these can be overridden with environment variables of the same name
SYSTEMD_DEFAULT_UNIT = "default.target" # systemd.exe --unit=default.target
SYSTEMD_DEFAULT_TARGET = "multi-user.target" # DefaultUnit fallback
# SYSTEMD_LOG_LEVEL ="info" # systemd.exe --log-level
# SYSTEMD_LOG_TARGET = "journal-or-kmsg" # systemd.exe --log-target
# SYSTEMD_LOG_LOCATION = no" # systemd.exe --log-location
# SYSTEMD_SHOW_STATUS = "auto" # systemd.exe --show-status
SYSTEMD_STANDARD_INPUT = "null"
SYSTEMD_STANDARD_OUTPUT = "journal" # systemd.exe --default-standard-output
SYSTEMD_STANDARD_ERROR = "inherit" # systemd.exe --default-standard-error
SYSTEMD_IGNORES0 = "always"
SYSTEMD_IGNORES1 = "default" # see _ignore_units
SYSTEMD_IGNORES2 = "" # may point to a directory
SYSTEMD_IGNORES3 = "" # may point to a directory

EXEC_SPAWN = False
EXEC_DUP2 = True
REMOVE_LOCK_FILE: bool = False
BOOT_PID_MIN: int = 0
BOOT_PID_MAX: int = -9
PROC_MAX_DEPTH: int = 100
EXPAND_VARS_MAXDEPTH: int = 20
EXPAND_KEEP_VARS: bool = True
RESTART_FAILED_UNITS: bool = True
ACTIVE_IF_ENABLED = False
OK_CONDITION_FAILURE = True

TAIL_CMDS = ["/bin/tail", "/usr/bin/tail", "/usr/local/bin/tail"]
LESS_CMDS = ["/bin/less", "/usr/bin/less", "/usr/local/bin/less"]
CAT_CMDS = ["/bin/cat", "/usr/bin/cat", "/usr/local/bin/cat"]

# The systemd default was NOTIFY_SOCKET="/var/run/systemd/notify"
_notify_socket_folder = "{RUN}/systemd" # alias /run/systemd
_journal_log_folder: str = "{LOG}/journal"

SYSTEMCTL_DEBUG_LOG: str = "{LOG}/systemctl.debug.log"
SYSTEMCTL_EXTRA_LOG: str = "{LOG}/systemctl.log"

_default_targets: List[str] = ["poweroff.target", "rescue.target", "sysinit.target", "basic.target", "multi-user.target", "graphical.target", "reboot.target"]
_feature_targets: List[str] = ["network.target", "remote-fs.target", "local-fs.target", "timers.target", "nfs-client.target"]
_all_common_targets: List[str] = ["default.target"] + _default_targets + _feature_targets

# inside a docker we pretend the following
_all_common_enabled: List[str] = ["default.target", "multi-user.target", "remote-fs.target"]
_all_common_disabled: List[str] = ["graphical.target", "resue.target", "nfs-client.target"]

target_requires = {"graphical.target": "multi-user.target", "multi-user.target": "basic.target", "basic.target": "sockets.target"}
target_alias = {"default.target": "multi-user.target", "timers.target": "sockets.target", "network.target": "basic.target"}

_runlevel_mappings: Dict[str, str] = {} # the official list
_runlevel_mappings["0"] = "poweroff.target"
_runlevel_mappings["1"] = "rescue.target"
_runlevel_mappings["2"] = "multi-user.target"
_runlevel_mappings["3"] = "multi-user.target"
_runlevel_mappings["4"] = "multi-user.target"
_runlevel_mappings["5"] = "graphical.target"
_runlevel_mappings["6"] = "reboot.target"

_sysv_mappings: Dict[str, str] = {} # by rule of thumb
_sysv_mappings["$local_fs"] = "local-fs.target"
_sysv_mappings["$network"] = "network.target"
_sysv_mappings["$remote_fs"] = "remote-fs.target"
_sysv_mappings["$timer"] = "timers.target"


# sections from conf
Unit = "Unit"
Service = "Service"
Socket = "Socket"
Install = "Install"

# https://tldp.org/LDP/abs/html/exitcodes.html
# https://freedesktop.org/software/systemd/man/systemd.exec.html#id-1.20.8
EXIT_SUCCESS = 0
EXIT_FAILURE = 1

def strINET(value: int) -> str:
    if value == socket.SOCK_DGRAM:
        return "UDP"
    if value == socket.SOCK_STREAM:
        return "TCP"
    if value == socket.SOCK_RAW:
        return "RAW"
    if value == socket.SOCK_RDM:
        return "RDM"
    if value == socket.SOCK_SEQPACKET:
        return "SEQ"
    return "<?>"

def strYes(value: Union[str, bool, None]) -> str:
    if value is True:
        return "yes"
    if not value:
        return "no"
    return str(value)
def strE(part: Union[str, int, float, None]) -> str:
    if not part:
        return NIX
    if part is True:
        return ALL
    return str(part)
def strQ(part: Union[str, int, None]) -> str:
    if part is None:
        return NIX
    if isinstance(part, int):
        return str(part)
    return "'%s'" % part
def shell_cmd(cmd: List[str]) -> str:
    return " ".join([strQ(part) for part in cmd])
def to_intN(value: Optional[str], default: Optional[int] = None) -> Optional[int]:
    if not value:
        return default
    try:
        return int(value)
    except (ValueError, TypeError):
        return default
def to_int(value: Union[str, int], default: int = 0) -> int:
    try:
        return int(value)
    except (ValueError, TypeError):
        return default
def to_list(value: Union[str, List[str], Tuple[str], Tuple[str, ...], None]) -> List[str]:
    if not value:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    return str(value or "").split(",")
def wordlist(value: Iterable[str]) -> List[str]:
    return list(_wordlist(value))
def _wordlist(value: Iterable[str]) -> Iterator[str]:
    for val in value:
        if not val:
            continue
        for elem in val.split(" "):
            name = elem.strip()
            if not name:
                continue
            yield name
def commalist(value: Iterable[str]) -> List[str]:
    return list(_commalist(value))
def _commalist(value: Iterable[str]) -> Iterator[str]:
    for val in value:
        if not val:
            continue
        for elem in val.strip().split(","):
            name = elem.strip()
            if not name:
                continue
            yield name
def int_mode(value: str, default: Optional[int] = None) -> Optional[int]:
    try:
        return int(value, 8)
    except (ValueError, TypeError):
        return default
def unit_of(module: str) -> str:
    if "." not in module:
        return module + ".service"
    return module
def o22(part: str) -> str:
    if isinstance(part, str):
        if len(part) <= 22:
            return part
        return part[:5] + "..." + part[-14:]
    return part
def o44(part: str) -> str:
    if isinstance(part, str):
        if len(part) <= 44:
            return part
        return part[:10] + "..." + part[-31:]
    return part
def o77(part: str) -> str:
    if isinstance(part, str):
        if len(part) <= 77:
            return part
        return part[:20] + "..." + part[-54:]
    return part
def delayed(attempt: int, suffix: str = ".") -> str:
    if not attempt:
        return "..%s" % (suffix)
    if attempt < 10:
        return "%+i%s" % (attempt, suffix)
    return "%i%s" % (attempt, suffix)
def fnmatched(text: str, *patterns: str) -> bool:
    if not patterns:
        return True
    for pattern in patterns:
        if not pattern:
            return True
        if fnmatch.fnmatchcase(text, pattern):
            return True
    return False

def unit_name_escape(text: str) -> str:
    # https://www.freedesktop.org/software/systemd/man/systemd.unit.html#id-1.6
    esc = re.sub("([^a-zA-Z0-9:_./])", lambda m: "\\x%02x" % ord(m.group(1)[0]), text)
    return esc.replace("/", "-")
def unit_name_unescape(text: str) -> str:
    esc = text.replace("-", "/")
    return re.sub("\\\\x(..)", lambda m: "%c" % chr(int(m.group(1), 16)), esc)

def has_dir(root: Optional[str]) -> bool:
    if not root:
        return False
    if not root.strip(os.path.sep):
        return False
    return True
def is_good_root(root: Optional[str]) -> bool:
    if not root or not has_dir(root):
        return True
    return root.strip(os.path.sep).count(os.path.sep) > 1
def os_path(root: Optional[str], path: str) -> str:
    if not root or not has_dir(root):
        return path
    if not path:
        return path
    if is_good_root(root) and path.startswith(root):
        return path
    if path.startswith(os.path.sep):
        path1 = path[1:]
        if path1.startswith(os.path.sep):
            logg.log(DEBUG_STATUS, "path starting with '//' is not moved to _root: %s", path)
            return path # real systemd accepts //paths as well
        else:
            return os.path.join(root, path1)
    else:
        logg.log(DEBUG_STATUS, "adding _root prefix to path being not absolute: %s", path)
        return os.path.join(root, path)
def path_replace_extension(path: str, old: str, new: str) -> str:
    if path.endswith(old):
        path = path[:-len(old)]
    return path + new
def get_exist_path(paths: List[str]) -> Optional[str]:
    for p in paths:
        if os.path.exists(p):
            return p
    return None

def os_getlogin() -> str:
    """ NOT using os.getlogin() """
    return pwd.getpwuid(os.geteuid()).pw_name

def get_runtime_dir() -> str:
    explicit = os.environ.get("XDG_RUNTIME_DIR", "")
    if explicit:
        return explicit
    user = os_getlogin()
    return "/tmp/run-"+user
def get_RUN(root: bool = False) -> str:
    tmp_var = get_TMP(root)
    if has_dir(_root):
        tmp_var = _root
    if root:
        for p in ("/run", "/var/run", "{tmp_var}/run"):
            path = p.format(**locals())
            if os.path.isdir(path) and os.access(path, os.W_OK):
                return path
        os.makedirs(path) # "/tmp/run"
        return path
    else:
        uid = get_USER_ID(root)
        for p in ("/run/user/{uid}", "/var/run/user/{uid}", "{tmp_var}/run-{uid}"):
            path = p.format(**locals())
            if os.path.isdir(path) and os.access(path, os.W_OK):
                return path
        os.makedirs(path, 0o700) # "/tmp/run/user/{uid}"
        return path
def get_PID_DIR(root: bool = False) -> str:
    if root:
        return get_RUN(root)
    else:
        return os.path.join(get_RUN(root), "run") # compat with older systemctl.py

def get_home() -> str:
    if NEVER: # pragma: no cover
        explicit = os.environ.get("HOME", "")   # >> On Unix, an initial ~ (tilde) is replaced by the
        if explicit:                            # environment variable HOME if it is set; otherwise
            return explicit                     # the current users home directory is looked up in the
        uid = os.geteuid()                      # password directory through the built-in module pwd.
        return pwd.getpwuid(uid).pw_name        # An initial ~user i looked up directly in the
    return os.path.expanduser("~")              # password directory. << from docs(os.path.expanduser)
def get_HOME(root: bool = False) -> str:
    if root:
        return "/root"
    return get_home()
def get_USER_ID(root: bool = False) -> int:
    ID = 0
    if root:
        return ID
    return os.geteuid()
def get_USER(root: bool = False) -> str:
    if root:
        return "root"
    uid = os.geteuid()
    return pwd.getpwuid(uid).pw_name
def get_GROUP_ID(root: bool = False) -> int:
    ID = 0
    if root:
        return ID
    return os.getegid()
def get_GROUP(root: bool = False) -> str:
    if root:
        return "root"
    gid = os.getegid()
    return grp.getgrgid(gid).gr_name
def get_TMP(root: bool = False) -> str:
    TMP = "/tmp"
    if root:
        return TMP
    return os.environ.get("TMPDIR", os.environ.get("TEMP", os.environ.get("TMP", TMP)))
def get_VARTMP(root: bool = False) -> str:
    VARTMP = "/var/tmp"
    if root:
        return VARTMP
    return os.environ.get("TMPDIR", os.environ.get("TEMP", os.environ.get("TMP", VARTMP)))
def get_SHELL(root: bool = False) -> str:
    SHELL = "/bin/sh"
    if root:
        return SHELL
    return os.environ.get("SHELL", SHELL)
def get_RUNTIME_DIR(root: bool = False) -> str:
    RUN = "/run"
    if root:
        return RUN
    return os.environ.get("XDG_RUNTIME_DIR", get_runtime_dir())
def get_CONFIG_HOME(root: bool = False) -> str:
    CONFIG = "/etc"
    if root:
        return CONFIG
    HOME = get_HOME(root)
    return os.environ.get("XDG_CONFIG_HOME", HOME + "/.config")
def get_CACHE_HOME(root: bool = False) -> str:
    CACHE = "/var/cache"
    if root:
        return CACHE
    HOME = get_HOME(root)
    return os.environ.get("XDG_CACHE_HOME", HOME + "/.cache")
def get_DATA_HOME(root: bool = False) -> str:
    SHARE = "/usr/share"
    if root:
        return SHARE
    HOME = get_HOME(root)
    return os.environ.get("XDG_DATA_HOME", HOME + "/.local/share")
def get_LOG_DIR(root: bool = False) -> str:
    LOGDIR = "/var/log"
    if root:
        return LOGDIR
    CONFIG = get_CONFIG_HOME(root)
    return os.path.join(CONFIG, "log")
def get_VARLIB_HOME(root: bool = False) -> str:
    VARLIB = "/var/lib"
    if root:
        return VARLIB
    CONFIG = get_CONFIG_HOME(root)
    return CONFIG
def expand_path(path: str, root: bool = False) -> str:
    HOME = get_HOME(root)
    RUN = get_RUN(root)
    LOG = get_LOG_DIR(root)
    XDG_DATA_HOME=get_DATA_HOME(root)
    XDG_CONFIG_HOME=get_CONFIG_HOME(root)
    XDG_RUNTIME_DIR=get_RUNTIME_DIR(root)
    return os.path.expanduser(path.replace("${", "{").format(**locals()))

def shutil_fchown(fileno: int, user: Optional[str], group: Optional[str]) -> None:
    if user or group:
        uid, gid = -1, -1
        if user:
            uid = pwd.getpwnam(user).pw_uid
            gid = pwd.getpwnam(user).pw_gid
        if group:
            gid = grp.getgrnam(group).gr_gid
        os.fchown(fileno, uid, gid)
def shutil_setuid(user: Optional[str] = None, group: Optional[str] = None, xgroups: Optional[List[str]] = None) -> Dict[str, str]:
    """ set fork-child uid/gid (returns pw-info env-settings)"""
    if group:
        gid = grp.getgrnam(group).gr_gid
        os.setgid(gid)
        logg.debug("setgid %s for %s", gid, strQ(group))
        groups = [gid]
        try:
            os.setgroups(groups)
            logg.debug("setgroups %s < (%s)", groups, group)
        except OSError as e: # pragma: no cover (it will occur in non-root mode anyway)
            logg.debug("setgroups %s < (%s) >> %s", groups, group, e)
    if user:
        pw = pwd.getpwnam(user)
        gid = pw.pw_gid
        gname = grp.getgrgid(gid).gr_name
        if not group:
            os.setgid(gid)
            logg.debug("setgid %s for user %s", gid, strQ(user))
        groupnames = [g.gr_name for g in grp.getgrall() if user in g.gr_mem]
        groups = [g.gr_gid for g in grp.getgrall() if user in g.gr_mem]
        if xgroups:
            groups += [g.gr_gid for g in grp.getgrall() if g.gr_name in xgroups and g.gr_gid not in groups]
        if not groups:
            if group:
                gid = grp.getgrnam(group).gr_gid
            groups = [gid]
        try:
            os.setgroups(groups)
            logg.debug("setgroups %s > %s ", groups, groupnames)
        except OSError as e: # pragma: no cover (it will occur in non-root mode anyway)
            logg.debug("setgroups %s > %s >> %s", groups, groupnames, e)
        uid = pw.pw_uid
        os.setuid(uid)
        logg.debug("setuid %s for user %s", uid, strQ(user))
        home = pw.pw_dir
        shell = pw.pw_shell
        logname = pw.pw_name
        return {"USER": user, "LOGNAME": logname, "HOME": home, "SHELL": shell}
    return {}

def shutil_truncate(filename: str) -> None:
    """ truncates the file (or creates a new empty file)"""
    filedir = os.path.dirname(filename)
    if not os.path.isdir(filedir):
        os.makedirs(filedir)
    with open(filename, "w") as f:
        f.write("")

# http://stackoverflow.com/questions/568271/how-to-check-if-there-exists-a-process-with-a-given-pid
def pid_exists(pid: int) -> bool:
    """Check whether pid exists in the current process table."""
    if pid is None: # pragma: no cover (is never null)
        logg.log(DEBUG_KILLALL, "pid is none")
        return False
    return _pid_exists(int(pid))
def _pid_exists(pid: int) -> bool:
    """Check whether pid exists in the current process table.
    UNIX only.
    """
    if pid < 0:
        return False
    if pid == 0:
        # According to "man 2 kill" PID 0 refers to every process
        # in the process group of the calling process.
        # On certain systems 0 is a valid PID but we have no way
        # to know that in a portable fashion.
        raise ValueError('invalid PID 0')
    try:
        os.kill(pid, 0)
    except OSError as err:
        if err.errno == errno.EPERM:  # pylint: disable=simplifiable-if-statement
            # EPERM clearly means there's a process to deny access to
            return True
        else:
            # "man 2 kill" names possible errno as (EINVAL, EPERM, ESRCH)
            # ESRCH == No such process (can be expected)
            return False
    else:
        return True
def pid_zombie(pid: int) -> bool:
    """ may be a pid exists but it is only a zombie """
    if pid is None:
        return False
    return _pid_zombie(int(pid))
def _pid_zombie(pid: int) -> bool:
    """ may be a pid exists but it is only a zombie """
    if pid < 0:
        return False
    if pid == 0:
        # According to "man 2 kill" PID 0 refers to every process
        # in the process group of the calling process.
        # On certain systems 0 is a valid PID but we have no way
        # to know that in a portable fashion.
        raise ValueError('invalid PID 0')
    check = _proc_pid_status.format(**locals())
    try:
        with open(check) as f:
            for line in f:
                if line.startswith("State:"):
                    return "Z" in line
    except IOError as e:
        if e.errno != errno.ENOENT:
            logg.error("%s (%s) >> %s", check, e.errno, e)  # pragma: no cover
    return False

def get_unit_type(module: str) -> Optional[str]:
    name, ext = os.path.splitext(module)
    if len(ext) > 5: # [".service", ".socket", ".target"]:
        return ext[1:] # atleast 5 characters
    return None

def checkprefix(cmd: str) -> Tuple[str, str]:
    prefix = ""
    for i, c in enumerate(cmd):
        if c in "-+!@:|":
            prefix = prefix + c
        else:
            newcmd = cmd[i:]
            return prefix, newcmd
    return prefix, ""

class ExecMode(NamedTuple):
    mode: str
    check: bool
    nouser: bool
    noexpand: bool
    argv0: bool
def exec_path(cmd: str) -> Tuple[ExecMode, str]:
    """ Hint: exec_path values are usually not moved by --root (while load_path are)"""
    prefix, newcmd = checkprefix(cmd)
    check = "-" not in prefix
    nouser = "+" in prefix or "!" in prefix
    noexpand = ":" in prefix
    argv0 = "@" in prefix
    mode = ExecMode(prefix, check, nouser, noexpand, argv0)
    return mode, newcmd
class LoadMode(NamedTuple):
    mode: str
    check: bool
def load_path(ref: str) -> Tuple[LoadMode, str]:
    """ Hint: load_path values are usually moved by --root (while exec_path are not)"""
    prefix, filename = "", ref
    while filename.startswith("-"):
        prefix = prefix + filename[0]
        filename = filename[1:]
    check = "-" not in prefix
    mode = LoadMode(prefix, check)
    return mode, filename

# https://github.com/phusion/baseimage-docker/blob/rel-0.9.16/image/bin/my_init
def ignore_signals_and_raise_keyboard_interrupt(signame: str) -> None:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    raise KeyboardInterrupt(signame)

_default_dict_type: Type[Dict[str, List[str]]] = collections.OrderedDict
_default_conf_type: Type[Dict[str, Dict[str, List[str]]]] = collections.OrderedDict

class SystemctlConfData:
    """ A *.service files has a structure similar to an *.ini file so
        that data is structured in sections and values. Actually the
        values are lists - the raw data is in .getlist(). Otherwise
        .get() will return the first line that was encountered. """
    _defaults: Dict[str, str]
    _conf_type: Type[Dict[str, Dict[str, List[str]]]]
    _dict_type: Type[Dict[str, List[str]]]
    _allow_no_value: bool
    _conf: Dict[str, Dict[str, List[str]]]
    _files: List[str]
    def __init__(self, defaults: Optional[Dict[str, str]] = None, dict_type: Optional[Type[Dict[str, List[str]]]] = None, conf_type: Optional[Type[Dict[str, Dict[str, List[str]]]]] = None, allow_no_value: bool = False) -> None:
        self._defaults = defaults or {}
        self._conf_type = conf_type or _default_conf_type
        self._dict_type = dict_type or _default_dict_type
        self._allow_no_value = allow_no_value
        self._conf = self._conf_type()
        self._files = []
    def defaults(self) -> Dict[str, str]:
        return self._defaults
    def sections(self) -> List[str]:
        return list(self._conf.keys())
    def add_section(self, section: str) -> None:
        if section not in self._conf:
            self._conf[section] = self._dict_type()
    def has_section(self, section: str) -> bool:
        return section in self._conf
    def has_option(self, section: str, option: str) -> bool:
        if section not in self._conf:
            return False
        return option in self._conf[section]
    def set(self, section: str, option: str, value: Optional[str]) -> None:
        if section not in self._conf:
            self._conf[section] = self._dict_type()
        if value is None:
            self._conf[section][option] = []
        elif option not in self._conf[section]:
            self._conf[section][option] = [value]
        else:
            self._conf[section][option].append(value)
    def getstr(self, section: str, option: str, default: Optional[str] = None, allow_no_value: bool = False) -> str:
        done = self.get(section, option, strE(default), allow_no_value)
        if done is None:
            return strE(default)
        return done
    def get(self, section: str, option: str, default: Optional[str] = None, allow_no_value: bool = False) -> Optional[str]:
        allow_no_value = allow_no_value or self._allow_no_value
        if section not in self._conf:
            if default is not None:
                return default
            if allow_no_value:
                return None
            logg.warning("section %s does not exist", section)
            logg.warning("  have %s", self.sections())
            raise AttributeError(F"section {section} does not exist")
        if option not in self._conf[section]:
            if default is not None:
                return default
            if allow_no_value:
                return None
            raise AttributeError(F"option {option} in {section} does not exist")
        if not self._conf[section][option]: # i.e. an empty list
            if default is not None:
                return default
            if allow_no_value:
                return None
            raise AttributeError(F"option {option} in {section} is None")
        return self._conf[section][option][0] # the first line in the list of configs
    def getlist(self, section: str, option: str, default: Optional[List[str]] = None, allow_no_value: bool = False) -> List[str]:
        allow_no_value = allow_no_value or self._allow_no_value
        if section not in self._conf:
            if default is not None:
                return default
            if allow_no_value:
                return []
            logg.warning("section %s does not exist", section)
            logg.warning("  have %s", self.sections())
            raise AttributeError(F"section {section} does not exist")
        if option not in self._conf[section]:
            if default is not None:
                return default
            if allow_no_value:
                return []
            raise AttributeError(F"option {option} in {section} does not exist")
        return self._conf[section][option] # returns a list, possibly empty
    def filenames(self) -> List[str]:
        return self._files

class SystemctlConfigParser(SystemctlConfData):
    """ A *.service files has a structure similar to an *.ini file but it is
        actually not like it. Settings may occur multiple times in each section
        and they create an implicit list. In reality all the settings are
        globally uniqute, so that an 'environment' can be printed without
        adding prefixes. Settings are continued with a backslash at the end
        of the line.  """
    # def __init__(self, defaults=None, dict_type=None, allow_no_value=False):
    #   SystemctlConfData.__init__(self, defaults, dict_type, allow_no_value)
    def read(self, filename: str) -> 'SystemctlConfigParser': # FIXME: Self in python3.11
        self.read_unit_file(filename)
        return self
    def read_unit_file(self, filename: str) -> None:
        if os.path.isfile(filename):
            self._files.append(filename)
        with open(filename) as f:
            self.read_unit_data(filename, f)
    def read_unit_data(self, filename: str, lines: Iterable[str]) -> None:
        initscript = False
        initinfo = False
        section = "GLOBAL"
        nextline = False
        name, text = "", ""
        for orig_line in lines:
            if nextline:
                text += orig_line
                if text.rstrip().endswith("\\") or text.rstrip().endswith("\\\n"):
                    text = text.rstrip() + "\n"
                else:
                    self.set(section, name, text)
                    nextline = False
                continue
            line = orig_line.strip()
            if not line:
                continue
            if line.startswith("#"):
                continue
            if line.startswith(";"):
                continue
            if line.startswith(".include"):
                logg.error("the '.include' syntax is deprecated. Use x.service.d/ drop-in files!")
                includefile = re.sub(r'^\.include[ ]*', '', line).rstrip()
                if not os.path.isabs(includefile):
                    includefile = os.path.join(os.path.dirname(filename), includefile)
                else:
                    includefile = os_path(_root, includefile)
                if not os.path.isfile(includefile):
                    raise FileNotFoundError(2, "tried to include file that doesn't exist", includefile)
                self.read_unit_file(includefile)
                continue
            if line.startswith("["):
                x = line.find("]")
                if x > 0:
                    section = line[1:x]
                    self.add_section(section)
                continue
            m = re.match(r"(\w+) *=(.*)", line)
            if not m:
                logg.warning("bad ini line: %s", line)
                raise ValueError("bad ini line")
            name, text = m.group(1), m.group(2).strip()
            if text.endswith("\\") or text.endswith("\\\n"):
                nextline = True
                text = text + "\n"
            else:
                # hint: an empty line shall reset the value-list
                self.set(section, name, text and text or None)
        if nextline:
            self.set(section, name, text)
    def read_sysv_file(self, filename: str) -> 'SystemctlConfigParser':
        """ an LSB header is scanned and converted to (almost)
            equivalent settings of a SystemD ini-style input """
        initscript = False
        initinfo = False
        section = "GLOBAL"
        if os.path.isfile(filename):
            self._files.append(filename)
        with open(filename) as f:
            for orig_line in f:
                line = orig_line.strip()
                if line.startswith("#"):
                    if " BEGIN INIT INFO" in line:
                        initinfo = True
                        section = "init.d"
                    if " END INIT INFO" in line:
                        initinfo = False
                    if initinfo:
                        m = re.match(r"\S+\s*(\w[\w_-]*):(.*)", line)
                        if m:
                            key, val = m.group(1), m.group(2).strip()
                            self.set(section, key, val)
                    continue
        self.systemd_sysv_generator(filename)
        return self
    def systemd_sysv_generator(self, filename: str) -> None:
        """ see systemd-sysv-generator(8) """
        self.set(Unit, "SourcePath", filename)
        description = self.get("init.d", "Description", "")
        if description:
            self.set(Unit, "Description", description)
        check = self.get("init.d", "Required-Start", "")
        if check:
            for item in check.split(" "):
                if item.strip() in _sysv_mappings:
                    self.set(Unit, "Requires", _sysv_mappings[item.strip()])
        provides = self.get("init.d", "Provides", "")
        if provides:
            self.set(Install, "Alias", provides)
        # if already in multi-user.target then start it there.
        runlevels = self.getstr("init.d", "Default-Start", "3 5")
        for item in runlevels.split(" "):
            if item.strip() in _runlevel_mappings:
                self.set(Install, "WantedBy", _runlevel_mappings[item.strip()])
        self.set(Service, "Restart", "no")
        self.set(Service, "TimeoutSec", strE(DefaultMaximumTimeout))
        self.set(Service, "KillMode", "process")
        self.set(Service, "GuessMainPID", "no")
        # self.set(Service, "RemainAfterExit", "yes")
        # self.set(Service, "SuccessExitStatus", "5 6")
        self.set(Service, "ExecStart", filename + " start")
        self.set(Service, "ExecStop", filename + " stop")
        if description: # LSB style initscript
            self.set(Service, "ExecReload", filename + " reload")
        self.set(Service, "Type", "forking") # not "sysv" anymore

# UnitConfParser = ConfigParser.RawConfigParser
UnitConfParser = SystemctlConfigParser

class SystemctlConf:
    """ status of loaded *.service descriptors (and other unit files) from the system environment """
    data: SystemctlConfData
    env: Dict[str, str]
    status: Optional[Dict[str, str]]
    masked: Optional[str]
    module: Optional[str]
    nonloaded_path: str
    drop_in_files: Dict[str, str]
    _root: str
    _user_mode: bool
    def __init__(self, data: SystemctlConfData, module: Optional[str] = None) -> None:
        self.data = data # UnitConfParser
        self.env = {}
        self.status = None
        self.masked = None
        self.module = module
        self.nonloaded_path = ""
        self.drop_in_files = {}
        self._root = _root if has_dir(_root) else NIX
        self._user_mode = _user_mode
    def root_mode(self) -> bool:
        return not self._user_mode
    def is_loaded(self) -> str:
        files = self.data.filenames()
        if self.masked:
            return "masked"
        if len(files):
            return "loaded"
        return ""
    def filename(self) -> Optional[str]:
        """ returns the last filename that was parsed """
        files = self.data.filenames()
        if files:
            return files[0]
        return None
    def overrides(self) -> List[str]:
        """ drop-in files are loaded alphabetically by name, not by full path """
        return [self.drop_in_files[name] for name in sorted(self.drop_in_files)]
    def name(self) -> str:
        """ the unit id or defaults to the file name """
        name = self.module or ""
        filename = self.filename()
        if filename:
            name = os.path.basename(filename)
        return self.module or name
    def set(self, section: str, name: str, value: Optional[str]) -> None:
        return self.data.set(section, name, value)
    def get(self, section: str, name: str, default: Optional[str], allow_no_value: bool = False) -> str:
        return self.data.getstr(section, name, default, allow_no_value)
    def getlist(self, section: str, name: str, default: Optional[List[str]] = None, allow_no_value: bool = False) -> List[str]:
        return self.data.getlist(section, name, default or [], allow_no_value)
    def getbool(self, section: str, name: str, default: Optional[str] = None) -> bool:
        value = self.data.get(section, name, default or "no")
        if value:
            if value[0] in "TtYy123456789":
                return True
        return False

class SystemctlSocket:
    """ support for Socket unit descriptors """
    def __init__(self, conf: SystemctlConf, sock: socket.socket, skip: bool = False) -> None:
        self.conf = conf
        self.sock = sock
        self.skip = skip
    def fileno(self) -> int:
        return self.sock.fileno()
    def listen(self, backlog: Optional[int] = None) -> None:
        if backlog is None:
            backlog = DefaultListenBacklog
        dgram = (self.sock.type == socket.SOCK_DGRAM)
        if not dgram and not self.skip:
            self.sock.listen(backlog)
    def name(self) -> str:
        return self.conf.name()
    def addr(self) -> str:
        stream = self.conf.get(Socket, "ListenStream", "")
        dgram = self.conf.get(Socket, "ListenDatagram", "")
        return stream or dgram
    def close(self) -> None:
        self.sock.close()

class PresetFile:
    """ scanning *.preset files to adjust the *.service default status """
    _files: List[str]
    _lines: List[str]
    def __init__(self) -> None:
        self._files = []
        self._lines = []
    def filename(self) -> Optional[str]:
        """ returns the last filename that was parsed """
        if self._files:
            return self._files[-1]
        return None
    def read(self, filename: str) -> "PresetFile": # FIXME: Self in python3.11
        self._files.append(filename)
        with open(filename) as f:
            for line in f:
                self._lines.append(line.strip())
        return self
    def get_preset(self, unit: str) -> Optional[str]:
        for line in self._lines:
            m = re.match(r"(enable|disable|ignore)\s+(\S+)", line)
            if m:
                status, pattern = m.group(1), m.group(2)
                if fnmatch.fnmatchcase(unit, pattern):
                    logg.debug("%s %s => %s %s", status, pattern, unit, strQ(self.filename()))
                    return status
        return None

class FixedPresetFile(PresetFile):
    """ systemctl3 extension - fixed unit as disabled or masked no matter what """
    def __init__(self, lines: Optional[List[str]] = None) -> None:
        PresetFile.__init__(self)
        if lines:
            self._lines = lines
    def lines(self) -> List[str]:
        return self._lines
    def get_fixed_preset(self, unit: str) -> Optional[str]:
        for line in self._lines:
            m = re.match(r"(enabled?|disabled?|ignored?|maske?d?)\s+(\S+)", line)
            if m:
                status, pattern = m.group(1), m.group(2)
                if fnmatch.fnmatchcase(unit, pattern):
                    return status
                if fnmatch.fnmatchcase(unit+".service", pattern):
                    return status
                if fnmatch.fnmatchcase(unit, pattern+".service"):
                    return status
        return None

# with waitlock(conf): self.start()
class waitlock:
    """ with-statement for mutex on modules - allowing to run multiple systemctl units in parallel, or guarding the global lock."""
    conf: SystemctlConf
    opened: int
    lockfolder: str
    def __init__(self, conf: SystemctlConf) -> None:
        self.conf = conf # currently unused
        self.opened = -1
        self.lockfolder = expand_path(_notify_socket_folder, conf.root_mode())
        try:
            folder = self.lockfolder
            if not os.path.isdir(folder):
                os.makedirs(folder)
        except OSError as e:
            logg.warning("oops >> %s", e)
    def lockfile(self) -> str:
        unit = ""
        if self.conf:
            unit = self.conf.name()
        return os.path.join(self.lockfolder, str(unit or "global") + ".lock")
    def __enter__(self) -> bool:
        try:
            lockfile = self.lockfile()
            lockname = os.path.basename(lockfile)
            self.opened = os.open(lockfile, os.O_RDWR | os.O_CREAT, 0o600)
            for attempt in range(int(MaxLockWait or DefaultMaximumTimeout)):
                try:
                    logg.log(DEBUG_FLOCK, "[%s] %s trying %s _______ ", os.getpid(), delayed(attempt), lockname)
                    fcntl.flock(self.opened, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    st = os.fstat(self.opened)
                    if not st.st_nlink:
                        logg.log(DEBUG_FLOCK, "[%s] %s %s got deleted, trying again", os.getpid(), delayed(attempt), lockname)
                        os.close(self.opened)
                        self.opened = os.open(lockfile, os.O_RDWR | os.O_CREAT, 0o600)
                        continue
                    content = "{ 'systemctl': %s, 'lock': '%s' }\n" % (os.getpid(), lockname)
                    os.write(self.opened, content.encode("utf-8"))
                    logg.log(DEBUG_FLOCK, "[%s] %s holding lock on %s", os.getpid(), delayed(attempt), lockname)
                    return True
                except IOError as e:
                    whom = os.read(self.opened, 4096)
                    os.lseek(self.opened, 0, os.SEEK_SET)
                    logg.info("[%s] %s systemctl locked by %s", os.getpid(), delayed(attempt), whom.rstrip())
                    time.sleep(1) # until MaxLockWait
                    continue
            logg.error("[%s] not able to get the lock to %s", os.getpid(), lockname)
        except OSError as e:
            logg.warning("[%s] oops %s >> %s", os.getpid(), str(type(e)), e)
        # TODO# raise Exception("no lock for %s", self.unit or "global")
        return False
    def __exit__(self, exc: Optional[Type[BaseException]], value: Optional[BaseException], traceback: Optional[TracebackType]) -> None:
        try:
            os.lseek(self.opened, 0, os.SEEK_SET)
            os.ftruncate(self.opened, 0)
            if REMOVE_LOCK_FILE: # an optional implementation
                lockfile = self.lockfile()
                lockname = os.path.basename(lockfile)
                os.unlink(lockfile) # ino is kept allocated because opened by this process
                logg.debug("[%s] lockfile removed for %s", os.getpid(), lockname)
            fcntl.flock(self.opened, fcntl.LOCK_UN)
            os.close(self.opened) # implies an unlock but that has happend like 6 seconds later
            self.opened = -1
        except OSError as e:
            logg.warning("oops >> %s", e)

class SystemctlWaitPID(NamedTuple):
    pid: Optional[int]
    returncode: Optional[int]
    signal: int

def must_have_failed(waitpid: SystemctlWaitPID, cmd: List[str]) -> SystemctlWaitPID:
    # found to be needed on ubuntu:16.04 to match test result from ubuntu:18.04 and other distros
    # .... I have tracked it down that python's os.waitpid() returns an exitcode==0 even when the
    # .... underlying process has actually failed with an exitcode<>0. It is unknown where that
    # .... bug comes from but it seems a bit serious to trash some very basic unix functionality.
    # .... Essentially a parent process does not get the correct exitcode from its own children.
    if cmd and cmd[0] == "/bin/kill":
        pid = None
        for arg in cmd[1:]:
            if not arg.startswith("-"):
                pid = arg
        if pid is None: # unknown $MAINPID
            if not waitpid.returncode:
                logg.error("waitpid %s did return %s => correcting as 11", cmd, waitpid.returncode)
            waitpid = SystemctlWaitPID(waitpid.pid, 11, waitpid.signal)
    return waitpid

def subprocess_waitpid(pid: int) -> SystemctlWaitPID:
    run_pid, run_stat = os.waitpid(pid, 0)
    return SystemctlWaitPID(run_pid, os.WEXITSTATUS(run_stat), os.WTERMSIG(run_stat))
def subprocess_testpid(pid: int) -> SystemctlWaitPID:
    run_pid, run_stat = os.waitpid(pid, os.WNOHANG)
    if run_pid:
        return SystemctlWaitPID(run_pid, os.WEXITSTATUS(run_stat), os.WTERMSIG(run_stat))
    else:
        return SystemctlWaitPID(pid, None, 0)

class SystemctlUnitName(NamedTuple):
    fullname: str
    name: str
    prefix: str
    instance: str
    suffix: str
    component: str

def parse_unit(fullname: str) -> SystemctlUnitName: # -> object(prefix, instance, suffix, ...., name, component)
    name, suffix = fullname, ""
    has_suffix = fullname.rfind(".")
    if has_suffix > 0:
        name = fullname[:has_suffix]
        suffix = fullname[has_suffix+1:]
    prefix, instance = name, ""
    has_instance = name.find("@")
    if has_instance > 0:
        prefix = name[:has_instance]
        instance = name[has_instance+1:]
    component = ""
    has_component = prefix.rfind("-")
    if has_component > 0:
        component = prefix[has_component+1:]
    return SystemctlUnitName(fullname, name, prefix, instance, suffix, component)

def time_to_seconds(text: str, maximum: float) -> float:
    value = 0.
    for part in str(text).split(" "):
        item = part.strip()
        if item == "infinity":
            return maximum
        if item.endswith("m"):
            val = item[:-1]
            if not val:
                continue
            try:
                value += 60 * int(val)
            except ValueError:
                value += 60 * (pow(10, len(val)) -1)
        elif item.endswith("min"):
            val = item[:-3]
            if not val:
                continue
            try:
                value += 60 * int(val)
            except ValueError:
                value += 60 * (pow(10, len(val)) -1)
        elif item.endswith("ms"):
            val = item[:-2]
            if not val:
                continue
            try:
                value += int(val) / 1000.
            except ValueError:
                pass
        elif item.endswith("s"):
            val = item[:-1]
            if not val:
                continue
            try:
                value += int(val)
            except ValueError:
                value += (pow(10, len(val)) -1)
        else:
            val = item
            if not val:
                continue
            try:
                value += int(val)
            except ValueError:
                value += (pow(10, len(val)) -1)
    if value > maximum:
        return maximum
    if not value and text.strip() == "0":
        return 0.
    if not value:
        return 1.
    return value
def seconds_to_time(seconds: float) -> str:
    seconds = float(seconds)
    mins = int(int(seconds) / 60)
    secs = int(int(seconds) - (mins * 60))
    msecs = int(int(seconds * 1000) - (secs * 1000 + mins * 60000))
    if mins and secs and msecs:
        return "%smin %ss %sms" % (mins, secs, msecs)
    elif mins and secs:
        return "%smin %ss" % (mins, secs)
    elif secs and msecs:
        return "%ss %sms" % (secs, msecs)
    elif mins and msecs:
        return "%smin %sms" % (mins, msecs)
    elif mins:
        return "%smin" % (mins)
    else:
        return "%ss" % (secs)

def getBefore(conf: SystemctlConf) -> List[str]:
    result: List[str] = []
    beforelist = conf.getlist(Unit, "Before", [])
    for befores in beforelist:
        for before in befores.split(" "):
            name = before.strip()
            if name and name not in result:
                result.append(name)
    return result

def getAfter(conf: SystemctlConf) -> List[str]:
    result: List[str] = []
    afterlist = conf.getlist(Unit, "After", [])
    for afters in afterlist:
        for after in afters.split(" "):
            name = after.strip()
            if name and name not in result:
                result.append(name)
    return result

def compareAfter(confA: SystemctlConf, confB: SystemctlConf) -> int:
    idA = confA.name()
    idB = confB.name()
    for after in getAfter(confA):
        if after == idB:
            logg.debug("%s After %s", idA, idB)
            return -1
    for after in getAfter(confB):
        if after == idA:
            logg.debug("%s After %s", idB, idA)
            return 1
    for before in getBefore(confA):
        if before == idB:
            logg.debug("%s Before %s", idA, idB)
            return 1
    for before in getBefore(confB):
        if before == idA:
            logg.debug("%s Before %s", idB, idA)
            return -1
    return 0

def conf_sortedAfter(conflist: Iterable[SystemctlConf], cmp: Callable[[SystemctlConf, SystemctlConf], int] = compareAfter) -> List[SystemctlConf]:
    # the normal sorted() does only look at two items
    # so if "A after C" and a list [A, B, C] then
    # it will see "A = B" and "B = C" assuming that
    # "A = C" and the list is already sorted.
    #
    # To make a totalsorted we have to create a marker
    # that informs sorted() that also B has a relation.
    # It only works when 'after' has a direction, so
    # anything without 'before' is a 'after'. In that
    # case we find that "B after C".
    class SortTuple:
        def __init__(self, rank: int, conf: SystemctlConf) -> None:
            self.rank = rank
            self.conf = conf
    sortlist = [SortTuple(0, conf) for conf in conflist]
    for check in range(len(sortlist)): # maxrank = len(sortlist)
        changed = 0
        for A in range(len(sortlist)):
            for B in range(len(sortlist)):
                if A != B:
                    itemA = sortlist[A]
                    itemB = sortlist[B]
                    before = compareAfter(itemA.conf, itemB.conf)
                    if before > 0 and itemA.rank <= itemB.rank:
                        logg.log(DEBUG_AFTER, "  %-30s before %s", itemA.conf.name(), itemB.conf.name())
                        itemA.rank = itemB.rank + 1
                        changed += 1
                    if before < 0 and itemB.rank <= itemA.rank:
                        logg.log(DEBUG_AFTER, "  %-30s before %s", itemB.conf.name(), itemA.conf.name())
                        itemB.rank = itemA.rank + 1
                        changed += 1
        if not changed:
            logg.log(DEBUG_AFTER, "done in check %s of %s", check, len(sortlist))
            break
            # because Requires is almost always the same as the After clauses
            # we are mostly done in round 1 as the list is in required order
    for conf in conflist:
        logg.log(DEBUG_AFTER, ".. %s", conf.name())
    for item in sortlist:
        logg.log(DEBUG_AFTER, "(%s) %s", item.rank, item.conf.name())
    sortedlist = sorted(sortlist, key = lambda item: -item.rank)
    for item in sortedlist:
        logg.log(DEBUG_AFTER, "[%s] %s", item.rank, item.conf.name())
    return [item.conf for item in sortedlist]

def read_env_file(filename: str, root: Optional[str] = NIX) -> Iterator[Tuple[str, str]]:
    try:
        with open(os_path(root, filename)) as f:
            for real_line in f:
                line = real_line.strip()
                if not line or line.startswith("#"):
                    continue
                m = re.match(r"(?:export +)?([\w_]+)[=]'([^']*)'", line)
                if m:
                    yield m.group(1), m.group(2)
                    continue
                m = re.match(r'(?:export +)?([\w_]+)[=]"([^"]*)"', line)
                if m:
                    yield m.group(1), m.group(2)
                    continue
                m = re.match(r'(?:export +)?([\w_]+)[=](.*)', line)
                if m:
                    yield m.group(1), m.group(2)
                    continue
    except OSError as e:
        logg.log(INFO_EXPAND, "while reading %s >> %s", filename, e)

class SystemctlUnitFiles:
    """ database of loaded unit descriptors and expansion helpers for them. """
    _root: str
    _user_mode: bool
    _user_getlogin: str
    _extra_vars: List[str]
    _SYSTEMD_UNIT_PATH: Optional[str]
    _SYSTEMD_SYSVINIT_PATH: Optional[str]
    _SYSTEMD_PRESET_PATH: Optional[str]
    _SYSTEMD_SYSTEMCTL_PATH: Optional[str]
    _loaded_unit_files: float
    _loaded_sysv_files: float
    _loaded_sysv_conf: Dict[str, SystemctlConf]
    _loaded_unit_conf: Dict[str, SystemctlConf]
    _file_for_sysv: Dict[str, str]
    _file_for_unit: Dict[str, str]
    _preset_file_list: Optional[Dict[str, PresetFile]]
    _systemctl_preset_list: Optional[Dict[str, FixedPresetFile]]
    _systemctl_ignores: List[str] = []
    def __init__(self, root: str = NIX) -> None:
        self._root = root if has_dir(root) else _root if has_dir(_root) else NIX
        self._user_mode = _user_mode
        self._user_getlogin = os_getlogin()
        self._extra_vars = _extra_vars
        self._SYSTEMD_UNIT_PATH = None
        self._SYSTEMD_SYSVINIT_PATH = None
        self._SYSTEMD_PRESET_PATH = None
        self._SYSTEMD_SYSTEMCTL_PATH = None
        # and the actual internal runtime state
        self._loaded_unit_files: float = 0.0 # time.time()
        self._loaded_sysv_files: float = 0.0 # time.time()
        self._loaded_sysv_conf = {} # /etc/init.d/name => config data
        self._loaded_unit_conf = {} # /etc/systemd/system/name.service => config data
        self._file_for_sysv = {} # name.service => /etc/init.d/name
        self._file_for_unit = {} # name.service => /etc/systemd/system/name.service
        self._preset_file_list = None # /etc/systemd/system-preset/* => file content
        self._systemctl_preset_list = None # /etc/systemctl/*.preset => file content
        ignores_0 = os.environ.get("SYSTEMD_IGNORESO", SYSTEMD_IGNORES0) # "always"
        ignores_1 = os.environ.get("SYSTEMD_IGNORES1", SYSTEMD_IGNORES1) # "default"
        ignores_2 = os.environ.get("SYSTEMD_IGNORES2", SYSTEMD_IGNORES2) # ""
        ignores_3 = os.environ.get("SYSTEMD_IGNORES3", SYSTEMD_IGNORES3) # ""
        self._fixed_preset_ignores_default = [ignores_3, ignores_2, ignores_1, ignores_0]
        self._fixed_preset_ignores = self._fixed_preset_ignores_default[:]
    def os_path(self, path: str) -> str:
        return os_path(self._root, path)
    def user(self) -> str:
        return self._user_getlogin
    def user_mode(self) -> bool:
        return self._user_mode
    def user_folder(self) -> str:
        for folder in self.user_folders():
            if folder:
                return folder
        raise FileNotFoundError("did not find any systemd/user folder")
    def system_folder(self) -> str:
        for folder in self.system_folders():
            if folder:
                return folder
        raise FileNotFoundError("did not find any systemd/system folder")
    def preset_folders(self) -> Iterable[str]:
        SYSTEMD_PRESET_PATH = self.get_SYSTEMD_PRESET_PATH()
        for path in SYSTEMD_PRESET_PATH.split(":"):
            if path.strip():
                yield expand_path(path.strip())
        if SYSTEMD_PRESET_PATH.endswith(":"):
            for p in _preset_folders:
                yield expand_path(p.strip())
    def systemctl_folders(self) -> Iterable[str]:
        SYSTEMD_SYSTEMCTL_PATH = self.get_SYSTEMD_SYSTEMCTL_PATH()
        for path in SYSTEMD_SYSTEMCTL_PATH.split(":"):
            if path.strip():
                yield expand_path(path.strip())
        if SYSTEMD_SYSTEMCTL_PATH.endswith(":"):
            for p in _systemctl_folders:
                yield expand_path(p.strip())
    def init_folders(self) -> Iterable[str]:
        SYSTEMD_SYSVINIT_PATH = self.get_SYSTEMD_SYSVINIT_PATH()
        for path in SYSTEMD_SYSVINIT_PATH.split(":"):
            if path.strip():
                yield expand_path(path.strip())
        if SYSTEMD_SYSVINIT_PATH.endswith(":"):
            for p in _init_folders:
                yield expand_path(p.strip())
    def user_folders(self) -> Iterable[str]:
        SYSTEMD_UNIT_PATH = self.get_SYSTEMD_UNIT_PATH()
        for path in SYSTEMD_UNIT_PATH.split(":"):
            if path.strip():
                yield expand_path(path.strip())
        if SYSTEMD_UNIT_PATH.endswith(":"):
            for p in _user_folders:
                yield expand_path(p.strip())
    def system_folders(self) -> Iterable[str]:
        SYSTEMD_UNIT_PATH = self.get_SYSTEMD_UNIT_PATH()
        for path in SYSTEMD_UNIT_PATH.split(":"):
            if path.strip():
                yield expand_path(path.strip())
        if SYSTEMD_UNIT_PATH.endswith(":"):
            for p in _system_folders:
                yield expand_path(p.strip())
    def get_SYSTEMD_UNIT_PATH(self) -> str:
        if self._SYSTEMD_UNIT_PATH is None:
            self._SYSTEMD_UNIT_PATH = os.environ.get("SYSTEMD_UNIT_PATH", ":")
        assert self._SYSTEMD_UNIT_PATH is not None
        return self._SYSTEMD_UNIT_PATH
    def get_SYSTEMD_SYSVINIT_PATH(self) -> str:
        if self._SYSTEMD_SYSVINIT_PATH is None:
            self._SYSTEMD_SYSVINIT_PATH = os.environ.get("SYSTEMD_SYSVINIT_PATH", ":")
        assert self._SYSTEMD_SYSVINIT_PATH is not None
        return self._SYSTEMD_SYSVINIT_PATH
    def get_SYSTEMD_PRESET_PATH(self) -> str:
        if self._SYSTEMD_PRESET_PATH is None:
            self._SYSTEMD_PRESET_PATH = os.environ.get("SYSTEMD_PRESET_PATH", ":")
        assert self._SYSTEMD_PRESET_PATH is not None
        return self._SYSTEMD_PRESET_PATH
    def get_SYSTEMD_SYSTEMCTL_PATH(self) -> str:
        if self._SYSTEMD_SYSTEMCTL_PATH is None:
            self._SYSTEMD_SYSTEMCTL_PATH = os.environ.get("SYSTEMD_SYSTEMCTL_PATH", ":")
        assert self._SYSTEMD_SYSTEMCTL_PATH is not None
        return self._SYSTEMD_SYSTEMCTL_PATH
    def unit_file_folders(self) -> Iterable[str]:
        """ if --user then these folders are preferred """
        if self.user_mode():
            for folder in self.user_folders():
                yield folder
        if TRUE:
            for folder in self.system_folders():
                yield folder
    def scan_unit_files(self, reload: bool = False) -> List[str]: # -> [ unit-names,... ]
        """ reads all unit files, returns the first filename for the unit given """
        if not self._loaded_unit_files or reload:
            self._loaded_unit_files = time.time()
            found = 0
            for folder in self.unit_file_folders():
                if not folder:
                    continue
                folder = self.os_path(folder)
                if not os.path.isdir(folder):
                    continue
                for name in os.listdir(folder):
                    path = os.path.join(folder, name)
                    if os.path.isdir(path):
                        continue
                    found = self.add_unit_file(name, path)
            logg.debug("found %s unit files", found)
        return list(self._file_for_unit.keys())
    def scan_sysv_files(self, reload: bool = False) -> List[str]: # -> [ unit-names,... ]
        """ reads all init.d files, returns the first filename when unit is a '.service' """
        if not self._loaded_sysv_files or reload:
            self._loaded_sysv_files = time.time()
            found = 0
            for folder in self.init_folders():
                if not folder:
                    continue
                folder = self.os_path(folder)
                if not os.path.isdir(folder):
                    continue
                for name in os.listdir(folder):
                    path = os.path.join(folder, name)
                    if os.path.isdir(path):
                        continue
                    found = self.add_sysv_file(name, path)
            logg.debug("found %s sysv files", found)
        return list(self._file_for_sysv.keys())
    def add_unit_file(self, name: str, path: str) -> int:
        service_name = name
        if service_name not in self._file_for_unit:
            self._file_for_unit[service_name] = path
        return len(self._file_for_unit)
    def add_sysv_file(self, name: str, path: str) -> int:
        service_name = name + ".service" # simulate systemd
        if service_name not in self._file_for_sysv:
            self._file_for_sysv[service_name] = path
        return len(self._file_for_sysv)
    def get_unit_file(self, module: Optional[str] = None) -> Optional[str]: # -> filename?
        """ file path for the given module (systemd) """
        self.scan_unit_files()
        if module and module in self._file_for_unit:
            return self._file_for_unit[module]
        if module and unit_of(module) in self._file_for_unit:
            return self._file_for_unit[unit_of(module)]
        return None
    def get_sysv_file(self, module: Optional[str] = None) -> Optional[str]: # -> filename?
        """ file path for the given module (sysv) """
        self.scan_sysv_files()
        if module and module in self._file_for_sysv:
            return self._file_for_sysv[module]
        if module and unit_of(module) in self._file_for_sysv:
            return self._file_for_sysv[unit_of(module)]
        return None
    def unit_file(self, module: Optional[str] = None) -> Optional[str]: # -> filename?
        """ file path for the given module (sysv or systemd) """
        path = self.get_unit_file(module)
        if path is not None:
            return path
        path = self.get_sysv_file(module)
        if path is not None:
            return path
        return None
    def is_sysv_file(self, filename: Optional[str]) -> Optional[bool]:
        """ for routines that have a special treatment for init.d services """
        self.unit_file() # scan all
        if not filename:
            return None
        if filename in self._file_for_unit.values():
            return False
        if filename in self._file_for_sysv.values():
            return True
        return None # not True
    def is_user_conf(self, conf: SystemctlConf) -> bool:
        if not conf: # pragma: no cover (is never null)
            return False
        filename = conf.nonloaded_path or conf.filename()
        if filename and "/user/" in filename:
            return True
        return False
    def not_user_conf(self, conf: SystemctlConf) -> bool:
        """ conf can not be started as user service (when --user)"""
        if conf is None: # pragma: no cover (is never null)
            return True
        if not self.user_mode():
            logg.debug("%s no --user mode >> accept", strQ(conf.filename()))
            return False
        if self.is_user_conf(conf):
            logg.debug("%s is /user/ conf >> accept", strQ(conf.filename()))
            return False
        # to allow for 'docker run -u user' with system services
        user = self.get_User(conf)
        if user and user == self.user():
            logg.debug("%s with User=%s >> accept", strQ(conf.filename()), user)
            return False
        return True
    def find_drop_in_files(self, unit: str) -> Dict[str, str]:
        """ search for some.service.d/extra.conf files """
        result: Dict[str, str] = {}
        basename_d = unit + ".d"
        for folder in self.unit_file_folders():
            if not folder:
                continue
            folder = self.os_path(folder)
            override_d = os_path(folder, basename_d)
            if not os.path.isdir(override_d):
                continue
            for name in os.listdir(override_d):
                path = os.path.join(override_d, name)
                if os.path.isdir(path):
                    continue
                if not path.endswith(".conf"):
                    continue
                if name not in result:
                    result[name] = path
        return result
    def load_unit_template_conf(self, module: Optional[str]) -> Optional[SystemctlConf]: # -> conf?
        """ read the unit template with a UnitConfParser (systemd) """
        if module and "@" in module:
            unit = parse_unit(module)
            service = "%s@.service" % unit.prefix
            conf = self.load_unit_conf(service)
            if conf:
                conf.module = module
            return conf
        return None
    def is_masked_path(self, path: str) -> Optional[str]:
        if os.path.islink(path) and os.readlink(path).startswith("/dev/"):
            return os.readlink(path)
        return None
    def load_unit_conf(self, module: Optional[str]) -> Optional[SystemctlConf]: # -> conf?
        """ read the unit file with a UnitConfParser (systemd) """
        path = self.get_unit_file(module)
        if not path:
            return None
        if path in self._loaded_unit_conf:
            return self._loaded_unit_conf[path]
        masked = self.is_masked_path(path)
        drop_in_files: Dict[str, str] = {}
        data = UnitConfParser()
        if not masked:
            data.read_unit_file(path)
            drop_in_files = self.find_drop_in_files(os.path.basename(path))
            # load in alphabetic order, irrespective of location
            for name in sorted(drop_in_files):
                path = drop_in_files[name]
                data.read_unit_file(path)
        conf = SystemctlConf(data, module)
        conf.masked = masked
        conf.nonloaded_path = path # if masked
        conf.drop_in_files = drop_in_files
        conf._root = self._root  # pylint: disable=protected-access
        self._loaded_unit_conf[path] = conf
        return conf
    def load_sysv_conf(self, module: Optional[str]) -> Optional[SystemctlConf]: # -> conf?
        """ read the unit file with a UnitConfParser (sysv) """
        path = self.get_sysv_file(module)
        if not path:
            return None
        if path in self._loaded_sysv_conf:
            return self._loaded_sysv_conf[path]
        data = UnitConfParser()
        data.read_sysv_file(path)
        conf = SystemctlConf(data, module)
        conf._root = self._root  # pylint: disable=protected-access
        self._loaded_sysv_conf[path] = conf
        return conf
    def load_conf(self, module: Optional[str]) -> Optional[SystemctlConf]: # -> conf | None(not-found)
        """ read the unit file with a UnitConfParser (sysv or systemd) """
        try:
            conf = self.load_unit_conf(module)
            if conf is not None:
                return conf
            conf = self.load_unit_template_conf(module)
            if conf is not None:
                return conf
            conf = self.load_sysv_conf(module)
            if conf is not None:
                return conf
        except Exception as e:  # pylint: disable=broad-exception-caught
            logg.warning("%s not loaded >> %s", module, e)
        return None
    def default_conf(self, module: str, description: Optional[str] = None) -> SystemctlConf: # -> conf
        """ a unit conf that can be printed to the user where
            attributes are empty and loaded() is False """
        data = UnitConfParser()
        data.set(Unit, "Description", description or ("NOT-FOUND " + str(module)))
        # assert(not data.is_loaded())
        conf = SystemctlConf(data, module)
        conf._root = self._root  # pylint: disable=protected-access
        return conf
    def get_conf(self, module: str) -> SystemctlConf: # -> conf (conf | default-conf)
        """ accept that a unit does not exist
            and return a unit conf that says 'not-loaded' """
        conf = self.load_conf(module)
        if conf is not None:
            return conf
        return self.default_conf(module)
    def match_unit_templates(self, modules: Optional[List[str]] = None) -> Iterable[str]: # -> generate[ unit ]
        """ make a file glob on all known template units (systemd areas).
            It returns no modules (!!) if no modules pattern were given.
            The module string should contain an instance name already. """
        modules = to_list(modules)
        if not modules:
            return
        self.scan_unit_files()
        for item in sorted(self._file_for_unit.keys()):
            if "@" not in item:
                continue
            service_unit = parse_unit(item)
            for module in modules:
                if "@" not in module:
                    continue
                module_unit = parse_unit(module)
                if service_unit.prefix == module_unit.prefix:
                    yield "%s@%s.%s" % (service_unit.prefix, module_unit.instance, service_unit.suffix)
    def match_unit_files(self, modules: Optional[List[str]] = None) -> Iterable[str]: # -> generate[ unit ]
        """ make a file glob on all known units (systemd areas).
            It returns all modules if no modules pattern were given.
            Also a single string as one module pattern may be given. """
        suffix = ".service"
        modules = to_list(modules)
        self.scan_unit_files()
        for item in sorted(self._file_for_unit.keys()):
            if "." not in item:
                pass
            elif not modules:
                yield item
            elif [module for module in modules if fnmatch.fnmatchcase(item, module)]:
                yield item
            elif [module for module in modules if module+suffix == item]:
                yield item
    def match_sysv_files(self, modules: Optional[List[str]] = None) -> Iterable[str]: # -> generate[ unit ]
        """ make a file glob on all known units (sysv areas).
            It returns all modules if no modules pattern were given.
            Also a single string as one module pattern may be given. """
        suffix = ".service"
        modules = to_list(modules)
        self.scan_sysv_files()
        for item in sorted(self._file_for_sysv.keys()):
            if not modules:
                yield item
            elif [module for module in modules if fnmatch.fnmatchcase(item, module)]:
                yield item
            elif [module for module in modules if module+suffix == item]:
                yield item
    def match_units(self, modules: Optional[List[str]] = None) -> List[str]: # -> [ units,.. ]
        """ Helper for about any command with multiple units which can
            actually be glob patterns on their respective unit name.
            It returns all modules if no modules pattern were given.
            Also a single string as one module pattern may be given. """
        found: List[str] = []
        for unit in self.match_unit_files(modules):
            if unit not in found:
                found.append(unit)
        for unit in self.match_unit_templates(modules):
            if unit not in found:
                found.append(unit)
        for unit in self.match_sysv_files(modules):
            if unit not in found:
                found.append(unit)
        return found
    def list_all(self) -> List[Tuple[str, str, str]]:
        """ the basic loading state of all units """
        self.unit_file() # scan all
        result: List[Tuple[str, str, str]] = []
        for name, value in self._file_for_unit.items():
            result += [(name, "Unit", value)]
        for name, value in self._file_for_sysv.items():
            result += [(name, "SysV", value)]
        return result
    def each_target_file(self) -> Iterable[Tuple[str, str]]:
        folders = self.system_folders()
        if self.user_mode():
            folders = self.user_folders()
        for folder1 in folders:
            folder = self.os_path(folder1)
            if not os.path.isdir(folder):
                continue
            for filename in os.listdir(folder):
                if filename.endswith(".target"):
                    yield (filename, os.path.join(folder, filename))
    def get_target_conf(self, module: str) -> SystemctlConf: # -> conf (conf | default-conf)
        """ accept that a unit does not exist
            and return a unit conf that says 'not-loaded' """
        conf = self.load_conf(module)
        if conf is not None:
            return conf
        target_conf = self.default_conf(module)
        if module in target_requires:
            target_conf.set(Unit, "Requires", target_requires[module])
        elif module in target_alias:
            target_conf.set(Unit, "Requires", target_alias[module])
        return target_conf
    def get_target_list(self, module: str) -> List[str]:
        """ the Requires= in target units are only accepted if known """
        target = module
        if "." not in target:
            target += ".target"
        targets = [target]
        conf = self.get_target_conf(module)
        requires = conf.get(Unit, "Requires", "")
        if requires in target_alias:
            requires = target_alias[requires]
        while requires in target_requires:
            targets = [requires] + targets
            requires = target_requires[requires]
        logg.debug("the [%s] requires %s", module, targets)
        return targets
    def get_InstallTargets(self, conf: SystemctlConf, section: str = Install, default: Optional[str] = None) -> List[str]:
        if not conf:
            return [default] if default else []
        targets = wordlist(conf.getlist(section, "WantedBy", [], True))
        if not targets:
            return [default] if default else []
        return targets
    def get_TimeoutStartSec(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None) -> float:
        timeout = conf.get(section, "TimeoutSec", default or strE(DefaultTimeoutStartSec))
        timeout = conf.get(section, "TimeoutStartSec", timeout)
        return time_to_seconds(timeout, DefaultMaximumTimeout)
    def get_SocketTimeoutSec(self, conf: SystemctlConf, section: str = Socket, default: Optional[str] = None) -> float:
        timeout = conf.get(section, "TimeoutSec", default or strE(DefaultTimeoutStartSec))
        return time_to_seconds(timeout, DefaultMaximumTimeout)
    def get_RemainAfterExit(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None) -> bool:
        return conf.getbool(section, "RemainAfterExit", default or "no")
    def get_RuntimeDirectoryPreserve(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None) -> bool:
        return conf.getbool(section, "RuntimeDirectoryPreserve", default or "no")
    def get_RuntimeDirectory(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None) -> str:
        return self.expand_special(conf.get(section, "RuntimeDirectory", default or ""), conf)
    def get_StateDirectory(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None) -> str:
        return self.expand_special(conf.get(section, "StateDirectory", default or ""), conf)
    def get_CacheDirectory(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None) -> str:
        return self.expand_special(conf.get(section, "CacheDirectory", default or ""), conf)
    def get_LogsDirectory(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None) -> str:
        return self.expand_special(conf.get(section, "LogsDirectory", default or ""), conf)
    def get_ConfigurationDirectory(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None) -> str:
        return self.expand_special(conf.get(section, "ConfigurationDirectory", default or ""), conf)
    def get_RuntimeDirectoryMode(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None) -> str:
        return conf.get(section, "RuntimeDirectoryMode", default or "")
    def get_StateDirectoryMode(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None) -> str:
        return conf.get(section, "StateDirectoryMode", default or "")
    def get_CacheDirectoryMode(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None) -> str:
        return conf.get(section, "CacheDirectoryMode", default or "")
    def get_LogsDirectoryMode(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None) -> str:
        return conf.get(section, "LogsDirectoryMode", default or "")
    def get_ConfigurationDirectoryMode(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None) -> str:
        return conf.get(section, "ConfigurationDirectoryMode", default or "")
    def get_WorkingDirectory(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None) -> str:
        return conf.get(section, "WorkingDirectory", default or "")
    def get_TimeoutStopSec(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None) -> float:
        timeout = conf.get(section, "TimeoutSec", default or strE(DefaultTimeoutStartSec))
        timeout = conf.get(section, "TimeoutStopSec", timeout)
        return time_to_seconds(timeout, DefaultMaximumTimeout)
    def get_SendSIGKILL(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None) -> bool:
        return conf.getbool(section, "SendSIGKILL", default or "yes")
    def get_SendSIGHUP(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None) -> bool:
        return conf.getbool(section, "SendSIGHUP", default or "no")
    def get_KillMode(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None) -> str:
        return conf.get(section, "KillMode", default or "control-group")
    def get_KillSignal(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None) -> str:
        return conf.get(section, "KillSignal", default or "SIGTERM")
    def get_StartLimitBurst(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None) -> int:
        defaults = DefaultStartLimitBurst
        return to_int(conf.get(section, "StartLimitBurst", default or strE(defaults)), defaults) # 5
    def get_StartLimitIntervalSec(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None, maximum: Optional[int] = None) -> float:
        maximum = maximum or DefaultMaximumTimeout * 5
        defaults = DefaultStartLimitIntervalSec
        interval = conf.get(section, "StartLimitIntervalSec", default or strE(defaults)) # 10s
        return time_to_seconds(interval, maximum)
    def get_RestartSec(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None, maximum: Optional[int] = None) -> float:
        maximum = maximum or DefaultMaximumTimeout
        delay = conf.get(section, "RestartSec", default or strE(DefaultRestartSec))
        return time_to_seconds(delay, maximum)
    def get_description(self, unit: str, default: str = NIX) -> str:
        return self.get_Description(self.load_conf(unit)) or default
    def get_Description(self, conf: Optional[SystemctlConf], section: str = Unit, default: str = NIX) -> str: # -> text
        """ Unit.Description could be empty sometimes """
        if not conf:
            return default or ""
        description = conf.get(section, "Description", default)
        return self.expand_special(description, conf)
    def get_User(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None) -> Optional[str]:
        return self.expand_special(conf.get(section, "User", default or ""), conf)
    def get_Group(self, conf: SystemctlConf, section: str = Service, default: Optional[str] = None) -> Optional[str]:
        return self.expand_special(conf.get(section, "Group", default or ""), conf)
    def get_SupplementaryGroups(self, conf: SystemctlConf, section: str = Service, default: Optional[List[str]] = None) -> List[str]:
        return self.expand_list(conf.getlist(section, "SupplementaryGroups", default or []), conf)
    def expand_list(self, group_lines: List[str], conf: SystemctlConf) -> List[str]:
        result = []
        for line in group_lines:
            for item in line.split():
                if item:
                    result.append(self.expand_special(item, conf))
        return result
    def expand_special(self, cmd: str, conf: SystemctlConf) -> str:
        """ expand %i %t and similar special vars. They are being expanded
            before any other expand_env takes place which handles shell-style
            $HOME references. """
        def xx(arg: str) -> str:
            return unit_name_unescape(arg)
        def yy(arg: str) -> str:
            return arg
        def get_confs(conf: SystemctlConf) -> Dict[str, str]:
            confs={"%": "%"}
            if conf is None: # pragma: no cover (is never null)
                return confs
            unit = parse_unit(conf.name())

            root = conf.root_mode()
            VARTMP = get_VARTMP(root)     # $TMPDIR              # "/var/tmp"
            TMP = get_TMP(root)           # $TMPDIR              # "/tmp"
            RUN = get_RUNTIME_DIR(root)   # $XDG_RUNTIME_DIR     # "/run"
            ETC = get_CONFIG_HOME(root)   # $XDG_CONFIG_HOME     # "/etc"
            DAT = get_VARLIB_HOME(root)   # $XDG_CONFIG_HOME     # "/var/lib"
            LOG = get_LOG_DIR(root)       # $XDG_CONFIG_HOME/log # "/var/log"
            CACHE = get_CACHE_HOME(root)  # $XDG_CACHE_HOME      # "/var/cache"
            HOME = get_HOME(root)         # $HOME or ~           # "/root"
            USER = get_USER(root)         # geteuid().pw_name    # "root"
            USER_ID = get_USER_ID(root)   # geteuid()            # 0
            GROUP = get_GROUP(root)       # getegid().gr_name    # "root"
            GROUP_ID = get_GROUP_ID(root) # getegid()            # 0
            SHELL = get_SHELL(root)       # $SHELL               # "/bin/sh"
            # confs["b"] = boot_ID
            confs["C"] = self.os_path(CACHE) # Cache directory root
            confs["E"] = self.os_path(ETC)   # Configuration directory root
            confs["F"] = strE(conf.filename())      # EXTRA
            confs["f"] = "/%s" % xx(unit.instance or unit.prefix)
            confs["h"] = HOME                       # User home directory
            # confs["H"] = host_NAME
            confs["i"] = yy(unit.instance)
            confs["I"] = xx(unit.instance)       # same as %i but escaping undone
            confs["j"] = yy(unit.component)      # final component of the prefix
            confs["J"] = xx(unit.component)      # unescaped final component
            confs["L"] = self.os_path(LOG)
            # confs["m"] = machine_ID
            confs["n"] = yy(unit.fullname)         # Full unit name
            confs["N"] = yy(unit.name)             # Same as "%n", but with the type suffix removed.
            confs["p"] = yy(unit.prefix)           # before the first "@" or same as %n
            confs["P"] = xx(unit.prefix)           # same as %p but escaping undone
            confs["s"] = SHELL
            confs["S"] = self.os_path(DAT)
            confs["t"] = self.os_path(RUN)
            confs["T"] = self.os_path(TMP)
            confs["g"] = GROUP
            confs["G"] = str(GROUP_ID)
            confs["u"] = USER
            confs["U"] = str(USER_ID)
            confs["V"] = self.os_path(VARTMP)
            return confs
        def get_conf1(m: Match[str]) -> str:
            confs = get_confs(conf)
            if m.group(1) in confs:
                return confs[m.group(1)]
            logg.log(INFO_EXPAND, "can not expand %%%s", m.group(1))
            return ""
        result = ""
        if cmd:
            result = re.sub("[%](.)", lambda m: get_conf1(m), cmd)
            logg.log(DEBUG_EXPAND, "expanded => %s", result)
        return result
    def extra_vars(self) -> List[str]:
        return self._extra_vars # from command line
    def get_env(self, conf: SystemctlConf) -> Dict[str, str]:
        env = os.environ.copy()
        for env_part in conf.getlist(Service, "Environment", []):
            for name, value in self.read_env_part(self.expand_special(env_part, conf)):
                env[name] = value # a '$word' is not special here (lazy expansion)
        for env_file in conf.getlist(Service, "EnvironmentFile", []):
            for name, value in self.read_env_file(self.expand_special(env_file, conf)):
                env[name] = self.expand_env(value, env) # but nonlazy expansion here
        logg.log(DEBUG_EXPAND, "extra-vars %s", self.extra_vars())
        for extra in self.extra_vars():
            if extra.startswith("@"):
                for name, value in self.read_env_file(extra[1:]):
                    logg.log(INFO_EXPAND, "override %s=%s", name, value)
                    env[name] = self.expand_env(value, env)
            else:
                for name, value in self.read_env_part(extra):
                    logg.log(INFO_EXPAND, "override %s=%s", name, value)
                    env[name] = value # a '$word' is not special here
        return env
    def expand_env(self, cmd: str, env: Dict[str, str]) -> str:
        def get_env1(m: Match[str]) -> str:
            name = m.group(1)
            if name in env:
                return env[name]
            namevar = "$%s" % name
            logg.log(DEBUG_EXPAND, "can not expand %s", namevar)
            return (EXPAND_KEEP_VARS and namevar or "")
        def get_env2(m: Match[str]) -> str:
            name = m.group(1)
            if name in env:
                return env[name]
            namevar = "${%s}" % name
            logg.log(DEBUG_EXPAND, "can not expand %s", namevar)
            return (EXPAND_KEEP_VARS and namevar or "")
        #
        maxdepth = EXPAND_VARS_MAXDEPTH
        expanded = re.sub(r"[$](\w+)", lambda m: get_env1(m), cmd.replace("\\\n", ""))
        for _ in range(maxdepth):
            new_text = re.sub(r"[$][{](\w+)[}]", lambda m: get_env2(m), expanded)
            if new_text == expanded:
                return expanded
            expanded = new_text
        logg.error("shell variable expansion exceeded maxdepth %s", maxdepth)
        return expanded
    def read_env_file(self, env_file: str) -> Iterable[Tuple[str, str]]: # -> generate[ (name,value) ]
        """ EnvironmentFile=<name> is being scanned """
        mode, env_file = load_path(env_file)
        real_file = self.os_path(env_file)
        if not os.path.exists(real_file):
            if mode.check:
                logg.error("file does not exist: %s", real_file)
            else:
                logg.log(DEBUG_EXPAND, "file does not exist: %s", real_file)
            return
        for name, value in read_env_file(env_file, self._root):
            yield name, value
    def read_env_part(self, env_part: str) -> Iterable[Tuple[str, str]]: # -> generate[ (name, value) ]
        """ Environment=<name>=<value> is being scanned """
        # systemd Environment= spec says it is a space-separated list of
        # assignments. In order to use a space or an equals sign in a value
        # one should enclose the whole assignment with double quotes:
        # Environment="VAR1=word word" VAR2=word3 "VAR3=$word 5 6"
        # and the $word is not expanded by other environment variables.
        try:
            joined = env_part.replace("\\\n", " ").strip()
            for found in re.finditer(r'\s*("[\w_]+=[^"]*"|[\w_]+=\S*)', joined):
                part = found.group(1)
                if part.startswith('"'):
                    part = part[1:-1]
                name, value = part.split("=", 1)
                yield name, value
        except OSError as e:
            logg.log(INFO_EXPAND, "while reading %s >> %s", env_part, e)
    def get_dependencies_unit(self, unit: str, styles: Optional[List[str]] = None) -> Dict[str, str]:
        styles = styles or ["Requires", "Wants", "Requisite", "BindsTo", "PartOf", "ConsistsOf",
                            ".requires", ".wants", "PropagateReloadTo", "Conflicts", ]
        conf = self.get_conf(unit)
        deps: Dict[str, str] = {}
        for style in styles:
            if style.startswith("."):
                for folder in self.unit_file_folders():
                    if not folder:
                        continue
                    require_path = os.path.join(folder, unit + style)
                    require_path = self.os_path(require_path)
                    if os.path.isdir(require_path):
                        for required in os.listdir(require_path):
                            if required not in deps:
                                deps[required] = style
            else:
                for requirelist in conf.getlist(Unit, style, []):
                    for required in requirelist.strip().split(" "):
                        deps[required.strip()] = style
        return deps
    def get_required_dependencies(self, unit: str, styles: Optional[List[str]] = None) -> Dict[str, str]:
        styles = styles or ["Requires", "Wants", "Requisite", "BindsTo",
                            ".requires", ".wants"]
        return self.get_dependencies_unit(unit, styles)
    def get_start_dependencies(self, unit: str, styles: Optional[List[str]] = None) -> Dict[str, List[str]]: # pragma: no cover
        """ the list of services to be started as well / TODO: unused """
        styles = styles or ["Requires", "Wants", "Requisite", "BindsTo", "PartOf", "ConsistsOf",
                            ".requires", ".wants"]
        deps: Dict[str, List[str]] = {}
        unit_deps = self.get_dependencies_unit(unit)
        for dep_unit, dep_style in unit_deps.items():
            if dep_style in styles:
                if dep_unit in deps:
                    if dep_style not in deps[dep_unit]:
                        deps[dep_unit].append(dep_style)
                else:
                    deps[dep_unit] = [dep_style]
                next_deps = self.get_start_dependencies(dep_unit)
                for dep, styles in next_deps.items():
                    for style in styles:
                        if dep in deps:
                            if style not in deps[dep]:
                                deps[dep].append(style)
                        else:
                            deps[dep] = [style]
        return deps
    def sorted_after(self, unitlist: List[str]) -> List[str]:
        """ get correct start order for the unit list (ignoring masked units) """
        conflist = [self.get_conf(unit) for unit in unitlist]
        if TRUE:
            conflist = []
            for unit in unitlist:
                conf = self.get_conf(unit)
                if conf.masked:
                    logg.debug("ignoring masked unit %s", unit)
                    continue
                conflist.append(conf)
        sortlist = conf_sortedAfter(conflist)
        return [item.name() for item in sortlist]
    def list_dependencies(self, unit: str, indent: Optional[str] = None) -> Iterable[str]:
        return self._list_dependencies(unit, "", indent)
    def list_all_dependencies(self, unit: str, indent: Optional[str] = None) -> Iterable[str]:
        return self._list_dependencies(unit, "notloaded+restrict", indent)
    def _list_dependencies(self, unit: str, show: str = NIX, indent: Optional[str] = None, mark: Optional[str] = None, loop: Optional[List[str]] = None) -> Iterable[str]:
        loop = loop if loop else []
        mapping: Dict[str, str] = {}
        mapping["Requires"] = "required to start"
        mapping["Wants"] = "wanted to start"
        mapping["Requisite"] = "required started"
        mapping["Bindsto"] = "binds to start"
        mapping["PartOf"] = "part of started"
        mapping[".requires"] = ".required to start"
        mapping[".wants"] = ".wanted to start"
        mapping["PropagateReloadTo"] = "(to be reloaded as well)"
        mapping["Conflicts"] = "(to be stopped on conflict)"
        restrict = ["Requires", "Requisite", "ConsistsOf", "Wants",
                    "BindsTo", ".requires", ".wants"]
        indent = indent or ""
        mark = mark or ""
        deps = self.get_dependencies_unit(unit)
        conf = self.get_conf(unit)
        if not conf.is_loaded():
            if "notloaded" in show:
                yield "%s(%s): %s" % (indent, unit, mark)
        else:
            yield "%s%s: %s" % (indent, unit, mark)
            for stop_recursion in ["Conflict", "conflict", "reloaded", "Propagate"]:
                if stop_recursion in mark:
                    return
            for dep in deps:  # pylint: disable=consider-using-dict-items
                if dep in loop:
                    logg.debug("detected loop at %s", dep)
                    continue
                new_loop = loop + list(deps.keys())
                new_indent = indent + "| "
                new_mark = deps[dep]
                if "restrict" not in show:
                    if new_mark not in restrict:
                        continue
                if new_mark in mapping:
                    new_mark = mapping[new_mark]
                restrict = ["Requires", "Wants", "Requisite", "BindsTo", "PartOf", "ConsistsOf",
                            ".requires", ".wants"]
                for line in self._list_dependencies(dep, show, new_indent, new_mark, new_loop):
                    yield line
    def list_start_dependencies_units(self, units: List[str]) -> List[Tuple[str, str]]:
        unit_order: List[str] = []
        deps: Dict[str, List[str]] = {}
        for unit in units:
            unit_order.append(unit)
            # unit_deps = self.get_start_dependencies(unit) # TODO
            unit_deps = self.get_dependencies_unit(unit)
            for dep_unit, styles in unit_deps.items():
                dep_styles = to_list(styles)
                for dep_style in dep_styles:
                    if dep_unit in deps:
                        if dep_style not in deps[dep_unit]:
                            deps[dep_unit].append(dep_style)
                    else:
                        deps[dep_unit] = [dep_style]
        deps_conf: List[SystemctlConf] = []
        for dep in deps:
            if dep in unit_order:
                continue
            conf = self.get_conf(dep)
            if conf.is_loaded():
                deps_conf.append(conf)
        for unit in unit_order:
            deps[unit] = ["Requested"]
            conf = self.get_conf(unit)
            if conf.is_loaded():
                deps_conf.append(conf)
        result: List[Tuple[str, str]] = []
        sortlist = conf_sortedAfter(deps_conf)
        for item in sortlist:
            line = (item.name(), "(%s)" % (" ".join(deps[item.name()])))
            result.append(line)
        return result
    def load_preset_files(self, *modules: str) -> List[str]: # -> [ preset-file-names,... ]
        """ reads all preset files, returns the scanned files """
        if self._preset_file_list is None:
            self._preset_file_list = {}
            assert self._preset_file_list is not None
            for folder in self.preset_folders():
                if not folder:
                    continue
                folder = self.os_path(folder)
                if not os.path.isdir(folder):
                    continue
                for name in os.listdir(folder):
                    if not name.endswith(".preset"):
                        continue
                    if name not in self._preset_file_list:
                        path = os.path.join(folder, name)
                        if os.path.isdir(path):
                            continue
                        preset = PresetFile().read(path)
                        self._preset_file_list[name] = preset
            logg.debug("found %s preset files", len(self._preset_file_list))
        return sorted([name for name in self._preset_file_list if fnmatched(name, *modules)])
    def get_preset_of_unit(self, unit: str) -> Optional[str]:
        """ get-preset [UNIT] check the *.preset of this unit
        """
        self.load_preset_files()
        assert self._preset_file_list is not None
        for filename in sorted(self._preset_file_list.keys()):
            preset = self._preset_file_list[filename]
            status = preset.get_preset(unit)
            if status:
                return status
        return None
    def load_systemctl_preset_files(self, *modules: str) -> List[str]: # -> [ preset-file-names,... ]
        """ reads all preset files, returns the scanned files """
        if self._systemctl_preset_list is None:
            self._systemctl_preset_list = {}
            assert self._systemctl_preset_list is not None
            for folder in self.systemctl_folders():
                if not folder:
                    continue
                folder = self.os_path(folder)
                if not os.path.isdir(folder):
                    continue
                for name in os.listdir(folder):
                    if not name.endswith(".preset"):
                        continue
                    if name not in self._systemctl_preset_list:
                        path = os.path.join(folder, name)
                        if os.path.isdir(path):
                            continue
                        preset: FixedPresetFile = FixedPresetFile().read(path) # type: ignore[assignment]
                        self._systemctl_preset_list[name] = preset
            logg.debug("found %s systemctl preset files", len(self._systemctl_preset_list))
        return sorted([name for name in self._systemctl_preset_list if fnmatched(name, *modules)])
    def get_fixed_preset_of_unit(self, unit: str, show_all: int = 0, force: bool = False) -> Optional[str]:
        """ get-fixed-preset [UNIT] check fixed preset status of this unit
        """
        self.load_systemctl_preset_files()
        assert self._systemctl_preset_list is not None
        for filename in sorted(self._systemctl_preset_list.keys()):
            preset = self._systemctl_preset_list[filename]
            status = preset.get_fixed_preset(unit)
            if status:
                logg.debug("fixed-preset[%s] -> %s", unit, status)
                return status
        logg.log(DEBUG_TARGET_LIST, "[%s] fixed-preset not found in a systemctl/*.preset file", unit)
        igno = self.fixed_preset_ignores(show_all, force)
        if igno:
            internal = FixedPresetFile(igno)
            status = internal.get_fixed_preset(unit)
            if status:
                logg.debug("fixed-preset[%s] => %s", unit, status)
                return status
        logg.debug("fixed-preset[%s] >> None", unit)
        return None
    def ignored_unit(self, unit: str) -> str:
        preset = self.get_fixed_preset_of_unit(unit)
        if preset and preset.startswith("mask"):
            return "masked"
        if preset and preset.startswith("disable"):
            return "disabled"
        return NIX
    def masked_unit(self, unit: str) -> Optional[str]:
        conf = self.get_conf(unit)
        return conf.masked
    def fixed_preset_ignores_default(self) -> List[str]:
        self._fixed_preset_ignores = self._fixed_preset_ignores_default[:]
        return self.fixed_preset_lines(self._fixed_preset_ignores)
    def fixed_preset_ignores(self, show_all: int = 0, force: bool = False) -> List[str]:
        if show_all:
            self._fixed_preset_ignores = self._fixed_preset_ignores_default[-1:]
            logg.debug("set fixed-preset to system = %s", self._fixed_preset_ignores)
            if force:
                self._fixed_preset_ignores = []
                logg.debug("set fixed-preset to empty = %s", self._fixed_preset_ignores)
        return self.fixed_preset_lines(self._fixed_preset_ignores)
    def fixed_preset_lines(self, fixed: List[str]) -> List[str]:
        igno = []
        for config in fixed:
            if not config:
                continue
            if "." not in config:
                config = F"{config}.preset"
            if config in _fixed_preset_configs:
                preset = FixedPresetFile(_fixed_preset_configs[config].splitlines())
                igno += preset.lines()
                logg.debug("fixed [%s] %s", config, preset.lines())
        logg.log(DEBUG_TARGET_LIST, "loaded fixed-preset patterns = %s", igno)
        return igno
    def check_env_conditions(self, conf: SystemctlConf, section: str = Unit, warning: int = logging.WARNING) -> List[str]:
        problems: List[str] = []
        unit = conf.name()
        for spec in ["ConditionEnvironment", "AssertEnvironment"]:
            warn = logging.ERROR if "Assert" in spec else warning
            checklist = conf.getlist(section, spec)
            for checkname in checklist:
                mode, want = checkprefix(checkname)
                wantvalue: Optional[str] = None
                if "=" in want:
                    name, wantvalue = want.split("=", 1)
                else:
                    name = want
                value = os.environ.get(name)
                if value is None:
                    if "!" not in mode:
                        logg.log(warn, "%s: %s - $%s not found", unit, spec, name)
                        problems += [spec]
                else:
                    if "!" in mode:
                        if wantvalue is not None and value == wantvalue:
                            logg.log(warn, "%s: %s - $%s wrong value - avoid '%s' have '%s'", unit, spec, name, wantvalue, value)
                            problems += [spec]
                        elif wantvalue is not None:
                            logg.debug("%s: %s - $%s was found - ok as avoid '%s' have '%s'", unit, spec, name, wantvalue, value)
                        else:
                            logg.log(warn, "%s: %s - $%s was found", unit, spec, name)
                            problems += [spec]
                    elif wantvalue is not None and value != wantvalue:
                        logg.log(warn, "%s: %s - $%s wrong value - want '%s' have '%s'", unit, spec, name, wantvalue, value)
                        problems += [spec]
        return problems
    def check_system_conditions(self, conf: SystemctlConf, section: str = Unit, warning: int = logging.WARNING) -> List[str]:
        problems: List[str] = []
        unit = conf.name()
        import platform
        for spec in ["ConditionArchitecture", "AssertArchitecture"]:
            warn = logging.ERROR if "Assert" in spec else warning
            checklist = conf.getlist(section, spec)
            for checkname in checklist:
                mode, want = checkprefix(checkname)
                have = platform.machine().replace("_", "-")
                if not want:
                    logg.debug("%s: %s - nothing to check", unit, spec)
                elif not have:
                    logg.info("%s: %s - nothing to check", unit, spec)
                elif have != want:
                    if "!" not in mode:
                        logg.log(warn, "%s: %s - want %s - have %s", unit, spec, want, have)
                        problems += [spec]
                else:
                    if "!" in mode:
                        logg.log(warn, "%s: %s - avoid %s - have %s", unit, spec, want, have)
                        problems += [spec]
        for spec in ["ConditionHost", "AssertHost"]:
            warn = logging.ERROR if "Assert" in spec else warning
            checklist = conf.getlist(section, spec)
            for checkname in checklist:
                mode, want = checkprefix(checkname)
                have = platform.node()
                if not want:
                    logg.debug("%s: %s - nothing to check", unit, spec)
                elif not have:
                    logg.info("%s: %s - nothing to check", unit, spec)
                elif have != want:
                    if "!" not in mode:
                        logg.log(warn, "%s: %s - want %s - have %s", unit, spec, want, have)
                        problems += [spec]
                else:
                    if "!" in mode:
                        logg.log(warn, "%s: %s - avoid %s - have %s", unit, spec, want, have)
                        problems += [spec]
        return problems
    def check_file_conditions(self, conf: SystemctlConf, section: str = Unit, warning: int = logging.WARNING) -> List[str]:
        # added in Systemctl 244
        problems: List[str] = []
        unit = conf.name()
        for spec in ["ConditionPathExistsGlob", "AssertPathExistsGlob"]:
            warn = logging.ERROR if "Assert" in spec else warning
            checklist = conf.getlist(section, spec)
            for checkfile in checklist:
                mode, filename = checkprefix(checkfile)
                filepath = self.os_path(filename)
                found = len(glob.glob(filepath))
                if found:
                    if "!" in mode:
                        logg.log(warn, "%s: %s - found %s files in: %s", unit, spec, found, filename)
                        problems += [spec+"="+checkfile]
                    else:
                        logg.debug("%s: %s ....found [%s]", unit, spec, filepath)
                else:
                    if "!" not in mode:
                        logg.log(warn, "%s: %s - no files found: %s", unit, spec, filename)
                        problems += [spec+"="+checkfile]
                    else:
                        logg.debug("%s: %s....notfound [%s]", unit, spec, filepath)
        for spec in ["ConditionPathExists", "ConditionPathIsDirectory", "ConditionPathIsSymbolicLink", "ConditionPathIsMountPoint",
                     "ConditionPathIsReadWrite", "ConditionDirectoryNotEmpty", "ConditionFileIsExecutable", "ConditionFileNotEmpty",
                     "AssertPathExists", "AssertPathIsDirectory", "AssertPathIsSymbolicLink", "AssertPathIsMountPoint",
                     "AssertPathIsReadWrite", "AssertDirectoryNotEmpty", "AssertFileIsExecutable", "AssertFileNotEmpty"]:
            warn = logging.ERROR if "Assert" in spec else warning
            checklist = conf.getlist(section, spec)
            if checklist:
                logg.info(" --> checking %s %s", spec, checklist)
            for checkfile in checklist:
                mode, checkname = checkprefix(checkfile)
                filename = self.expand_special(checkname, conf)
                if not os.path.isabs(filename):
                    logg.error("%s: %s - path not absolute: %s", unit, spec, filename)
                    problems += [spec+"="+checkfile]
                    continue
                filepath = os_path(NIX if filename.startswith("//") else self._root, filename)
                if not os.path.exists(filepath):
                    logg.error("not found %s", filepath)
                    if "!" not in mode:
                        logg.log(warn, "%s: %s - path not found: %s", unit, spec, filename)
                        problems += [spec+"="+checkfile]
                else:
                    if "PathExists" in spec:
                        if "!" in mode:
                            logg.log(warn, "%s: %s - must not exist: %s", unit, spec, filename)
                            problems += [spec+"="+checkfile]
                    if "FileNotEmpty" in spec:
                        if not os.path.isfile(filepath):
                            if "!" not in mode:
                                logg.log(warn, "%s: %s - not a file: %s", unit, spec, filename)
                                problems += [spec+"="+checkfile]
                        elif not os.path.getsize(filepath):
                            if "!" not in mode:
                                logg.log(warn, "%s: %s - file is empty: %s", unit, spec, filename)
                                problems += [spec+"="+checkfile]
                        else:
                            if "!" in mode:
                                logg.log(warn, "%s: %s - file is not empty: %s", unit, spec, filename)
                                problems += [spec+"="+checkfile]
                    if "DirectoryNotEmpty" in spec:
                        if not os.path.isdir(filepath):
                            if "!" not in mode:
                                logg.log(warn, "%s: %s - not a directory: %s", unit, spec, filename)
                                problems += [spec+"="+checkfile]
                        elif not os.listdir(filepath):
                            if "!" not in mode:
                                logg.log(warn, "%s: %s - directory is empty: %s", unit, spec, filename)
                                problems += [spec+"="+checkfile]
                        else:
                            if "!" in mode:
                                logg.log(warn, "%s: %s - directory is not empty: %s", unit, spec, filename)
                                problems += [spec+"="+checkfile]
                    if "IsDirectory" in spec:
                        if not os.path.isdir(filepath):
                            if "!" not in mode:
                                logg.log(warn, "%s: %s - not a directory: %s", unit, spec, filename)
                                problems += [spec+"="+checkfile]
                        else:
                            if "!" in mode:
                                logg.log(warn, "%s: %s - is a directory: %s", unit, spec, filename)
                                problems += [spec+"="+checkfile]
                    if "IsSymbolicLink" in spec:
                        if not os.path.islink(filepath):
                            if "!" not in mode:
                                logg.log(warn, "%s: %s - not a symbolic link: %s", unit, spec, filename)
                                problems += [spec+"="+checkfile]
                        else:
                            if "!" in mode:
                                logg.log(warn, "%s: %s - not a symbolic link: %s", unit, spec, filename)
                                problems += [spec+"="+checkfile]
                    if "IsMountPoint" in spec:
                        if not os.path.ismount(filepath):
                            if "!" not in mode:
                                logg.log(warn, "%s: %s - not a mount point: %s", unit, spec, filename)
                                problems += [spec+"="+checkfile]
                        else:
                            if "!" in mode:
                                logg.log(warn, "%s: %s - is a mount point: %s", unit, spec, filename)
                                problems += [spec+"="+checkfile]
                    if "IsReadWrite" in spec:
                        if not os.access(filepath, os.R_OK):
                            if "!" not in mode:
                                logg.log(warn, "%s: %s - not readable: %s", unit, spec, filename)
                                problems += [spec+"="+checkfile]
                        elif not os.access(filepath, os.W_OK):
                            if "!" not in mode:
                                logg.log(warn, "%s: %s - not writable: %s", unit, spec, filename)
                                problems += [spec+"="+checkfile]
                        else:
                            if "!" in mode:
                                logg.log(warn, "%s: %s - is readwrite: %s", unit, spec, filename)
                                problems += [spec+"="+checkfile]
                    if "IsExecutable" in spec:
                        if not os.access(filepath, os.X_OK):
                            if "!" not in mode:
                                logg.log(warn, "%s: %s - not executable: %s", unit, spec, filename)
                                problems += [spec+"="+checkfile]
                        else:
                            if "!" in mode:
                                logg.log(warn, "%s: %s - is executable: %s", unit, spec, filename)
                                problems += [spec+"="+checkfile]
        return problems
    def syntax_check(self, conf: SystemctlConf, *, conditions: bool = True) -> int:
        errors = 0
        if conditions:
            errors += len(self.check_file_conditions(conf, warning=logging.INFO)) # conditions may be get active later
        filename = conf.filename()
        if filename and filename.endswith(".service"):
            errors += self.syntax_check_service(conf)
        if TRUE:
            errors += self.syntax_check_enable(conf)
        return errors
    def syntax_check_enable(self, conf: SystemctlConf, section: str = Install) -> int:
        errors = 0
        unit = conf.name()
        targets = wordlist(conf.getlist(section, "WantedBy", []))
        for target in targets:
            if target not in target_requires and target not in target_alias:
                logg.error("%s: [Install] WantedBy unknown: %s", unit, target)
                logg.info(" must be in %s", list(target_requires.keys()))
                errors += 1
        return errors
    def syntax_check_service(self, conf: SystemctlConf, section: str = Service) -> int:
        unit = conf.name()
        if not conf.data.has_section(Service):
            logg.error(" %s: a .service file without [Service] section", unit)
            return 101
        errors = 0
        haveType = conf.get(section, "Type", "simple")
        haveExecStart = conf.getlist(section, "ExecStart", [])
        haveExecStop = conf.getlist(section, "ExecStop", [])
        haveExecReload = conf.getlist(section, "ExecReload", [])
        usedExecStart: List[str] = []
        usedExecStop: List[str] = []
        usedExecReload: List[str] = []
        if haveType not in ["simple", "exec", "forking", "notify", "oneshot", "dbus", "idle"]:
            logg.error(" %s: Failed to parse service type, ignoring: %s", unit, haveType)
            errors += 100
        for line in haveExecStart:
            mode, exe = exec_path(line)
            if not exe.startswith("/"):
                if mode.check:
                    logg.error("  %s: %s Executable path is not absolute.", unit, section)
                else:
                    logg.warning("%s: %s Executable path is not absolute.", unit, section)
                logg.info("%s: %s exe = %s", unit, section, exe)
                errors += 1
            usedExecStart.append(line)
        for line in haveExecStop:
            mode, exe = exec_path(line)
            if not exe.startswith("/"):
                if mode.check:
                    logg.error("  %s: %s Executable path is not absolute.", unit, section)
                else:
                    logg.warning("%s: %s Executable path is not absolute.", unit, section)
                logg.info("%s: %s exe = %s", unit, section, exe)
                errors += 1
            usedExecStop.append(line)
        for line in haveExecReload:
            mode, exe = exec_path(line)
            if not exe.startswith("/"):
                if mode.check:
                    logg.error("  %s: %s Executable path is not absolute.", unit, section)
                else:
                    logg.warning("%s: %s Executable path is not absolute.", unit, section)
                logg.info("%s: %s exe = %s", unit, section, exe)
                errors += 1
            usedExecReload.append(line)
        if haveType in ["simple", "exec", "notify", "forking", "idle"]:
            if not usedExecStart and not usedExecStop:
                logg.error(" %s: %s lacks both ExecStart and ExecStop= setting. Refusing.", unit, section)
                errors += 101
            elif not usedExecStart and haveType != "oneshot":
                logg.error(" %s: %s has no ExecStart= setting, which is only allowed for Type=oneshot services. Refusing.", unit, section)
                errors += 101
        if len(usedExecStart) > 1 and haveType != "oneshot":
            logg.error(" %s: there may be only one %s ExecStart statement (unless for 'oneshot' services)."
                       + "\n\t\t\tYou can use ExecStartPre / ExecStartPost to add additional commands.", unit, section)
            errors += 1
        if len(usedExecStop) > 1 and haveType != "oneshot":
            logg.info(" %s: there should be only one %s ExecStop statement (unless for 'oneshot' services)."
                      + "\n\t\t\tYou can use ExecStopPost to add additional commands (also executed on failed Start)", unit, section)
        if len(usedExecReload) > 1:
            logg.info(" %s: there should be only one %s ExecReload statement."
                      + "\n\t\t\tUse ' ; ' for multiple commands (ExecReloadPost or ExedReloadPre do not exist)", unit, section)
        if len(usedExecReload) > 0 and "/bin/kill " in usedExecReload[0]:
            logg.warning(" %s: the use of /bin/kill is not recommended for %s ExecReload as it is asynchronous."
                         + "\n\t\t\tThat means all the dependencies will perform the reload simultaneously / out of order.", unit, section)
        if conf.getlist(Service, "ExecRestart", []):  # pragma: no cover
            logg.error(" %s: there no such thing as an %s ExecRestart (ignored)", unit, section)
        if conf.getlist(Service, "ExecRestartPre", []):  # pragma: no cover
            logg.error(" %s: there no such thing as an %s ExecRestartPre (ignored)", unit, section)
        if conf.getlist(Service, "ExecRestartPost", []):  # pragma: no cover
            logg.error(" %s: there no such thing as an %s ExecRestartPost (ignored)", unit, section)
        if conf.getlist(Service, "ExecReloadPre", []):  # pragma: no cover
            logg.error(" %s: there no such thing as an %s ExecReloadPre (ignored)", unit, section)
        if conf.getlist(Service, "ExecReloadPost", []):  # pragma: no cover
            logg.error(" %s: there no such thing as an %s ExecReloadPost (ignored)", unit, section)
        if conf.getlist(Service, "ExecStopPre", []):  # pragma: no cover
            logg.error(" %s: there no such thing as an %s ExecStopPre (ignored)", unit, section)
        for env_file in conf.getlist(Service, "EnvironmentFile", []):
            if env_file.startswith("-"):
                continue
            if not os.path.isfile(self.os_path(self.expand_special(env_file, conf))):
                logg.error(" %s: Failed to load environment files: %s", unit, env_file)
                errors += 101
        return errors
    def exec_check(self, conf: SystemctlConf, env: Dict[str, str], section: str = Service, exectype: str = NIX) -> bool:
        if conf is None: # pragma: no cover (is never null)
            return True
        if not conf.data.has_section(section):
            return True  # pragma: no cover
        if self.is_sysv_file(conf.filename()):
            return True # we don't care about that
        unit = conf.name()
        abspath = 0
        notexists = 0
        badusers = 0
        badgroups = 0
        for execs in ["ExecStartPre", "ExecStart", "ExecStartPost", "ExecStop", "ExecStopPost", "ExecReload"]:
            if not execs.startswith(exectype):
                continue
            for cmd in conf.getlist(section, execs, []):
                mode, newcmd = self.expand_cmd(cmd, env, conf)
                if not newcmd:
                    continue
                exe = newcmd[0]
                if not exe:
                    continue
                if exe[0] != "/":
                    logg.error(" %s: Exec is not an absolute path:  %s=%s", unit, execs, cmd)
                    abspath += 1
                if not os.path.isfile(exe):
                    logg.error(" %s: Exec command does not exist: (%s) %s", unit, execs, exe)
                    if mode.check:
                        notexists += 1
                    newexe1 = os.path.join("/usr/bin", exe)
                    newexe2 = os.path.join("/bin", exe)
                    if os.path.exists(newexe1):
                        logg.error(" %s: but this does exist: %s  %s", unit, " " * len(execs), newexe1)
                    elif os.path.exists(newexe2):
                        logg.error(" %s: but this does exist: %s      %s", unit, " " * len(execs), newexe2)
        users = [conf.get(section, "User", ""), conf.get(section, "SocketUser", "")]
        groups = [conf.get(section, "Group", ""), conf.get(section, "SocketGroup", "")] + conf.getlist(section, "SupplementaryGroups")
        for user in users:
            if user:
                try: pwd.getpwnam(self.expand_special(user, conf))
                except (OSError, LookupError) as e:
                    logg.error(" %s: User does not exist: %s (%s)", unit, user, getattr(e, "__doc__", ""))
                    badusers += 1
        for group in groups:
            if group:
                try: grp.getgrnam(self.expand_special(group, conf))
                except (OSError, LookupError) as e:
                    logg.error(" %s: Group does not exist: %s (%s)", unit, group, getattr(e, "__doc__", ""))
                    badgroups += 1
        tmpproblems = 0
        for setting in ("RootDirectory", "RootImage", "BindPaths", "BindReadOnlyPaths",
                        "ReadWritePaths", "ReadOnlyPaths", "TemporaryFileSystem"):
            setting_value = conf.get(section, setting, "")
            if setting_value:
                logg.info("%s: %s private directory remounts ignored: %s=%s", unit, section, setting, setting_value)
                tmpproblems += 1
        for setting in ("PrivateTmp", "PrivateDevices", "PrivateNetwork", "PrivateUsers", "DynamicUser",
                        "ProtectSystem", "ProjectHome", "ProtectHostname", "PrivateMounts", "MountAPIVFS"):
            setting_yes = conf.getbool(section, setting, "no")
            if setting_yes:
                logg.info("%s: %s private directory option is ignored: %s=yes", unit, section, setting)
                tmpproblems += 1
        if not abspath and not notexists and not badusers and not badgroups:
            return True
        if TRUE:
            filename = strE(conf.filename())
            if len(filename) > 44:
                filename = o44(filename)
            logg.error(" !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!")
            if abspath:
                logg.error(" The SystemD ExecXY commands must always be absolute paths by definition.")
                time.sleep(1)
            if notexists:
                logg.error(" Oops, %s executable paths were not found in the current environment. Refusing.", notexists)
                time.sleep(1)
            if badusers or badgroups:
                logg.error(" Oops, %s user names and %s group names were not found. Refusing.", badusers, badgroups)
                time.sleep(1)
            if tmpproblems:
                logg.info("  Note, %s private directory settings are ignored. The application should not depend on it.", tmpproblems)
                time.sleep(1)
            logg.error(" !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!")
        return False
    def expand_cmd(self, cmd: str, env: Dict[str, str], conf: SystemctlConf) -> Tuple[ExecMode, List[str]]:
        mode, exe = exec_path(cmd)
        if mode.noexpand:
            newcmd = self.split_cmd(exe)
        else:
            newcmd = self.split_cmd_and_expand(exe, env, conf)
        if mode.argv0:
            if len(newcmd) > 1:
                del newcmd[1] # TODO: keep but allow execve calls to pick it up
        return mode, newcmd
    def split_cmd(self, cmd: str) -> List[str]:
        cmd2 = cmd.replace("\\\n", "")
        newcmd: List[str] = []
        for part in shlex.split(cmd2):
            newcmd += [part]
        return newcmd
    def split_cmd_and_expand(self, cmd: str, env: Dict[str, str], conf: SystemctlConf) -> List[str]:
        """ expand ExecCmd statements including %i and $MAINPID """
        cmd2 = cmd.replace("\\\n", "")
        # according to documentation, when bar="one two" then the expansion
        # of '$bar' is ["one","two"] and '${bar}' becomes ["one two"]. We
        # tackle that by expand $bar before shlex, and the rest thereafter.
        def get_env1(m: Match[str]) -> str:
            name = m.group(1)
            if name in env:
                return env[name]
            logg.log(DEBUG_EXPAND, "can not expand $%s", name)
            return ""  # empty string
        def get_env2(m: Match[str]) -> str:
            name = m.group(1)
            if name in env:
                return env[name]
            logg.log(DEBUG_EXPAND, "can not expand $%s}}", name)
            return ""  # empty string
        cmd3 = re.sub(r"[$](\w+)", lambda m: get_env1(m), cmd2)
        newcmd: List[str] = []
        for part in shlex.split(cmd3):
            part2 = self.expand_special(part, conf)
            newcmd += [re.sub(r"[$][{](\w+)[}]", lambda m: get_env2(m), part2)] # type: ignore[arg-type]
        return newcmd

class SystemctlStandardInpOutErr(NamedTuple):
    inp: TextIO
    out: TextIO
    err: TextIO

class SystemctlJournal:
    unitfiles: SystemctlUnitFiles
    _log_file: Dict[str, int]
    _log_hold: Dict[str, bytes]
    _log_folder: str
    no_pager: bool
    tail_cmds: List[str]
    less_cmds: List[str]
    cat_cmds: List[str]
    DefaultStandardInput: str
    DefaultStandardOutput: str
    DefaultStandardError: str
    def __init__(self, unitfiles: Optional[SystemctlUnitFiles] = None) -> None:
        self.unitfiles = unitfiles or SystemctlUnitFiles(_root)
        self.DefaultStandardInput=os.environ.get("SYSTEMD_STANDARD_INPUT", SYSTEMD_STANDARD_INPUT)
        self.DefaultStandardOutput=os.environ.get("SYSTEMD_STANDARD_OUTPUT", SYSTEMD_STANDARD_OUTPUT) # systemd.exe --default-standard-output
        self.DefaultStandardError=os.environ.get("SYSTEMD_STANDARD_ERROR", SYSTEMD_STANDARD_ERROR) # systemd.exe --default-standard-error
        self._log_file = {}
        self._log_hold = {}
        self._log_folder = _journal_log_folder
        self.tail_cmds = TAIL_CMDS
        self.less_cmds = LESS_CMDS
        self.cat_cmds = CAT_CMDS
        self.no_pager = _no_pager
        self.exec_spawn = EXEC_SPAWN
    def start_log_files(self, units: List[str]) -> None:
        self._log_file = {}
        self._log_hold = {}
        for unit in units:
            conf = self.unitfiles.load_conf(unit)
            if not conf:
                continue
            if self.skip_log(conf):
                continue
            log_path = self.get_log_from(conf)
            try:
                opened = os.open(log_path, os.O_RDONLY | os.O_NONBLOCK)
                self._log_file[unit] = opened
                self._log_hold[unit] = b""
            except OSError as e:
                logg.error("can not open %s log: %s >> %s", unit, log_path, e)
    def read_log_files(self, units: List[str]) -> None:
        self.print_log_files(units)
    def print_log_files(self, units: List[str], stdout: int = 1) -> int:
        BUFSIZE = LOG_BUFSIZE
        printed = 0
        for unit in units:
            if unit in self._log_file:
                new_text = b""
                while True:
                    buf = os.read(self._log_file[unit], BUFSIZE)
                    if not buf:
                        break
                    new_text += buf
                    continue
                text = self._log_hold[unit] + new_text
                if not text:
                    continue
                lines = text.split(b"\n")
                if not text.endswith(b"\n"):
                    self._log_hold[unit] = lines[-1]
                    lines = lines[:-1]
                for line in lines:
                    prefix = unit.encode("utf-8")
                    content = prefix+b": "+line+b"\n"
                    try:
                        os.write(stdout, content)
                        try:
                            os.fsync(stdout)
                        except OSError:
                            pass
                        printed += 1
                    except BlockingIOError:
                        pass
        return printed
    def stop_log_files(self, units: List[str]) -> None:
        for unit in units:
            try:
                if unit in self._log_file:
                    if self._log_file[unit]:
                        os.close(self._log_file[unit])
            except OSError as e: # pragma: no cover
                logg.error("can not close log: %s >> %s", unit, e)
        self._log_file = {}
        self._log_hold = {}
    def skip_log(self, conf: SystemctlConf) -> bool:
        if get_unit_type(conf.name()) not in ["service"]:
            return True
        std_out = conf.get(Service, "StandardOutput", self.DefaultStandardOutput)
        std_err = conf.get(Service, "StandardError", self.DefaultStandardError)
        out, err = False, False
        if std_out in ["null"]:
            out = True
        if std_out.startswith("file:"):
            out = True
        if std_err in ["inherit"]:
            std_err = std_out
        if std_err in ["null"]:
            err = True
        if std_err.startswith("file:"):
            err = True
        if std_err.startswith("append:"):
            err = True
        return out and err
    def log_unit_from(self, conf: SystemctlConf, lines: Optional[int] = None, follow: bool = False) -> int:
        cmd_args: List[Union[str, bytes]] = []
        return self.tail_log_file(self.get_log_from(conf), lines, follow, conf.name())
    def tail_log_file(self, log_path: str, lines: Optional[int] = None, follow: bool = False, unit: str = NIX) -> int:
        if follow:
            tail_cmd = get_exist_path(self.tail_cmds)
            if tail_cmd is None:
                print("tail command not found")
                return 1
            cmd = [tail_cmd, "-n", str(lines or 10), "-F", log_path]
            logg.debug("journalctl %s -> %s", unit, cmd)
            cmd_args = [arg for arg in cmd] # satisfy mypy
            if self.exec_spawn:
                return os.spawnvp(os.P_WAIT, cmd_args[0], cmd_args)
            return os.execvp(cmd_args[0], cmd_args) # pragma: no cover
        elif lines:
            tail_cmd = get_exist_path(self.tail_cmds)
            if tail_cmd is None:
                print("tail command not found")
                return 1
            cmd = [tail_cmd, "-n", str(lines or 10), log_path]
            logg.debug("journalctl %s -> %s", unit, cmd)
            cmd_args = [arg for arg in cmd] # satisfy mypy
            if self.exec_spawn:
                return os.spawnvp(os.P_WAIT, cmd_args[0], cmd_args)
            return os.execvp(cmd_args[0], cmd_args) # pragma: no cover
        elif self.no_pager:
            cat_cmd = get_exist_path(self.cat_cmds)
            if cat_cmd is None:
                print("cat command not found")
                return 1
            cmd = [cat_cmd, log_path]
            logg.debug("journalctl %s -> %s", unit, cmd)
            cmd_args = [arg for arg in cmd] # satisfy mypy
            if self.exec_spawn:
                return os.spawnvp(os.P_WAIT, cmd_args[0], cmd_args)
            return os.execvp(cmd_args[0], cmd_args) # pragma: no cover
        else:
            less_cmd = get_exist_path(self.less_cmds)
            if less_cmd is None:
                print("less command not found")
                return 1
            cmd = [less_cmd, log_path]
            env = os.environ.copy()
            env["LESSSECURE"] = "1"
            env.pop("LESSOPEN", None)
            env.pop("LESSCLOSE", None)
            logg.debug("journalctl %s -> %s", unit, cmd)
            cmd_args = [arg for arg in cmd] # satisfy mypy
            if self.exec_spawn:
                return os.spawnvpe(os.P_WAIT, cmd_args[0], cmd_args, env)
            return os.execvpe(cmd_args[0], cmd_args, env) # pragma: no cover
    def get_log_from(self, conf: SystemctlConf) -> str:
        return self.unitfiles.os_path(self.get_log(conf))
    def get_log(self, conf: SystemctlConf) -> str:
        """ /var/log/zzz.service.log or /var/log/default.unit.log """
        filename = os.path.basename(strE(conf.filename()))
        unitname = (conf.name() or "default")+".unit"
        name = filename or unitname
        log_folder = expand_path(self._log_folder, conf.root_mode())
        log_file = name.replace(os.path.sep, ".") + ".log"
        if log_file.startswith("."):
            log_file = "dot."+log_file
        return os.path.join(log_folder, log_file)
    def open_log(self, conf: SystemctlConf) -> TextIO:
        log_file = self.get_log_from(conf)
        log_folder = os.path.dirname(log_file)
        if not os.path.isdir(log_folder):
            os.makedirs(log_folder)
        return open(os.path.join(log_file), "a")
    def open_standard_log(self, conf: SystemctlConf) -> SystemctlStandardInpOutErr:
        out: Optional[TextIO]
        msg = ""
        std_inp = conf.get(Service, "StandardInput", self.DefaultStandardInput)
        std_out = conf.get(Service, "StandardOutput", self.DefaultStandardOutput)
        std_err = conf.get(Service, "StandardError", self.DefaultStandardError)
        inp, out, err = None, None, None
        if std_inp in ["null"]:
            inp = open(_dev_null, "r")
        elif std_inp.startswith("file:"):
            fname = std_inp[len("file:"):]
            if os.path.exists(fname):
                inp = open(fname, "r")
            else:
                inp = open(_dev_zero, "r")
        else:
            inp = open(_dev_zero, "r")
        assert inp is not None
        try:
            if std_out in ["null"]:
                out = open(_dev_null, "w")
            elif std_out.startswith("file:"):
                fname = std_out[len("file:"):]
                fdir = os.path.dirname(fname)
                if not os.path.exists(fdir):
                    os.makedirs(fdir)
                out = open(fname, "w")
            elif std_out.startswith("append:"):
                fname = std_out[len("append:"):]
                fdir = os.path.dirname(fname)
                if not os.path.exists(fdir):
                    os.makedirs(fdir)
                out = open(fname, "a")
        except OSError as e:
            msg += "\n%s >> %s" % (fname, e)
        except Exception as e: # pylint: disable=broad-exception-caught
            msg += "\n%s >> %s >> %s" % (fname, type(e), e)
        if out is None:
            out = self.open_log(conf)
            err = out
        assert out is not None
        try:
            if std_err in ["inherit"]:
                err = out
            elif std_err in ["null"]:
                err = open(_dev_null, "w")
            elif std_err.startswith("file:"):
                fname = std_err[len("file:"):]
                fdir = os.path.dirname(fname)
                if not os.path.exists(fdir):
                    os.makedirs(fdir)
                err = open(fname, "w")
            elif std_err.startswith("append:"):
                fname = std_err[len("append:"):]
                fdir = os.path.dirname(fname)
                if not os.path.exists(fdir):
                    os.makedirs(fdir)
                err = open(fname, "a")
        except OSError as e:
            msg += "\n%s >> %s" % (fname, e)
        if err is None:
            err = self.open_log(conf)
        assert err is not None
        if msg:
            err.write("ERROR:")
            err.write(msg.strip())
            err.write("\n")
        return SystemctlStandardInpOutErr(inp, out, err)

class SystemctlListenThread(threading.Thread):
    """ support LISTEN modules """
    def __init__(self, systemctl: 'Systemctl') -> None:
        threading.Thread.__init__(self, name="listen")
        self.systemctl = systemctl
        self.stopped = threading.Event()
    def stop(self) -> None:
        self.stopped.set()
    def run(self) -> None:
        READ_ONLY = select.POLLIN | select.POLLPRI | select.POLLHUP | select.POLLERR
        READ_WRITE = READ_ONLY | select.POLLOUT
        me = os.getpid()
        logg.log(DEBUG_INITLOOP, "[%s] listen: new thread", me)
        socketlist = self.systemctl.socketlist()
        if not socketlist:
            return
        logg.log(DEBUG_INITLOOP, "[%s] listen: start thread", me)
        listen = select.poll()
        for sock in socketlist:
            listen.register(sock, READ_ONLY)
            sock.listen()
            logg.debug("[%s] listen: %s :%s", me, sock.name(), sock.addr())
        timestamp = time.time()
        while not self.stopped.is_set():
            try:
                sleep_sec = self.systemctl.loop_sleep - (time.time() - timestamp)
                if sleep_sec < MinimumYield:
                    sleep_sec = MinimumYield
                sleeping = sleep_sec
                while sleeping > 2:
                    time.sleep(1) # accept signals atleast every second
                    sleeping = self.systemctl.loop_sleep - (time.time() - timestamp)
                    if sleeping < MinimumYield:
                        sleeping = MinimumYield
                        break
                time.sleep(sleeping) # remainder waits less that 2 seconds
                logg.log(DEBUG_INITLOOP, "[%s] listen: poll", me)
                accepting = listen.poll(100) # milliseconds
                logg.log(DEBUG_INITLOOP, "[%s] listen: poll (%s)", me, len(accepting))
                for sock_fileno, event in accepting:
                    for sock in socketlist:
                        if sock.fileno() == sock_fileno:
                            if not self.stopped.is_set():
                                if self.systemctl.loop_lock.acquire():
                                    logg.debug("[%s] listen: accept %s :%s", me, sock.name(), sock_fileno)
                                    self.systemctl.do_accept_socket_from(sock.conf, sock.sock)
            except Exception as e:
                logg.info("[%s] listen: interrupted >> %s", me, e)
                raise
        for sock in socketlist:
            try:
                listen.unregister(sock)
                sock.close()
            except OSError as e:
                logg.warning("[%s] listen: close socket >> %s", me, e)
        return

class Systemctl:
    """ emulation for systemctl commands """
    error: int
    _extra_vars: List[str]
    _force: bool
    _full: bool
    _no_ask_password: bool
    _no_legend: bool
    _now: int
    _preset_mode: str
    _quiet: bool
    _root: str
    _show_all: int
    _show_value: bool
    _unit_property: Optional[str]
    _unit_state: Optional[str]
    _unit_type: Optional[str]
    _systemd_version: int
    _pid_file_folder: str
    _sysinit_target: Optional[SystemctlConf]
    exit_mode: int
    init_mode: int
    journal: SystemctlJournal
    _boottime: Optional[float]
    _restarted_unit: Dict[str, List[float]]
    _restart_failed_units: Dict[str, float]
    _sockets: Dict[str, SystemctlSocket]
    loop_sleep: int
    loop_lock: threading.Lock
    unitfiles: SystemctlUnitFiles
    DefaultUnit: str
    DefaultTarget: str
    def __init__(self, root: Optional[str] = None) -> None:
        self._root = root if root and has_dir(root) else _root if _root and has_dir(_root) else NIX
        self.error = NOT_A_PROBLEM # program exitcode or process returncode
        self.DefaultUnit = os.environ.get("SYSTEMD_DEFAULT_UNIT", SYSTEMD_DEFAULT_UNIT)
        self.DefaultTarget = os.environ.get("SYSTEMD_DEFAULT_TARGET", SYSTEMD_DEFAULT_TARGET)
        # from command line options or the defaults
        self._extra_vars = _extra_vars
        self._force = _force
        self._full = _full
        self._no_ask_password = _no_ask_password
        self._no_legend = _no_legend
        self._now = _now
        self._preset_mode = _preset_mode
        self._quiet = _quiet
        self._show_all = _show_all
        self._show_value = _show_value
        self._only_what = commalist(_only_what) or [""]
        self._only_property = commalist(_only_property)
        self._only_state = commalist(_only_state)
        self._only_type = commalist(_only_type)
        # some common constants that may be changed
        self._systemd_version = SystemCompatibilityVersion
        # and the actual internal runtime state
        self._preset_file_list = None # /etc/systemd/system-preset/* => file content
        self._sysinit_target = None # stores a UnitConf()
        self.exit_mode = EXIT_MODE or 0
        self.init_mode = INIT_MODE or 0
        self._boottime = None # cache self.get_boottime()
        self._restarted_unit = {}
        self._restart_failed_units = {}
        self._sockets = {}
        self.loop_sleep = max(1, InitLoopSleep // INIT_MODE) if INIT_MODE else InitLoopSleep
        self.loop_lock = threading.Lock()
        self.unitfiles = SystemctlUnitFiles(self._root)
        self.journal = SystemctlJournal(self.unitfiles) # init-loop
    def get_unit_section(self, module: str, default: str = Service) -> str:
        return string.capwords(get_unit_type(module) or default)
    def get_unit_section_from(self, conf: SystemctlConf, default: str = Service) -> str:
        return self.get_unit_section(conf.name(), default)
    def list_service_units(self, *modules: str) -> List[Tuple[str, str, str]]: # -> [ (unit,loaded+active+substate,description) ]
        """ show all the service units """
        result: Dict[str, str] = {}
        active: Dict[str, str] = {}
        substate: Dict[str, str] = {}
        description: Dict[str, str] = {}
        for unit in self.unitfiles.match_units(to_list(modules)):
            result[unit] = "not-found"
            active[unit] = "inactive"
            substate[unit] = "dead"
            description[unit] = ""
            try:
                conf = self.unitfiles.get_conf(unit)
                result[unit] = "loaded"
                description[unit] = self.unitfiles.get_Description(conf)
                active[unit] = self.get_active_from(conf)
                substate[unit] = self.get_substate_from(conf) or "unknown"
            except OSError as e:
                logg.warning("list-units: %s", e)
            if self._only_state:
                if result[unit] in self._only_state:
                    pass
                elif active[unit] in self._only_state:
                    pass
                elif substate[unit] in self._only_state:
                    pass
                else:
                    del result[unit]
        return [(unit, result[unit] + " " + active[unit] + " " + substate[unit], description[unit]) for unit in sorted(result)]
    def list_units_modules(self, *modules: str) -> List[Tuple[str, str, str]]: # -> [ (unit,loaded,description) ]
        """ list-units [PATTERN]... -- List loaded units.
        If one or more PATTERNs are specified, only units matching one of
        them are shown. NOTE: This is the default command."""
        hint = "To show all installed unit files use 'systemctl list-unit-files'."
        result = self.list_service_units(*modules)
        if self._no_legend:
            return result
        found = "%s loaded units listed." % len(result)
        return result + [("", "", ""), (found, "", ""), (hint, "", "")]
    def list_service_unit_files(self, *modules: str) -> List[Tuple[str, str]]: # -> [ (unit,enabled) ]
        """ show all the service units and the enabled status"""
        logg.debug("list service unit files for %s", modules)
        result: Dict[str, Optional[SystemctlConf]] = {}
        enabled: Dict[str, str] = {}
        for unit in self.unitfiles.match_units(to_list(modules)):
            if self._only_type and get_unit_type(unit) not in self._only_type:
                continue
            result[unit] = None
            enabled[unit] = ""
            try:
                conf = self.unitfiles.get_conf(unit)
                if self.unitfiles.not_user_conf(conf):
                    result[unit] = None
                    continue
                result[unit] = conf
                enabled[unit] = self.enabled_from(conf)
            except OSError as e:
                logg.warning("list-units >> %s", e)
        return [(unit, enabled[unit]) for unit in sorted(result) if result[unit]]
    def list_target_unit_files(self, *modules: str) -> List[Tuple[str, str]]: # -> [ (unit,enabled) ]
        """ show all the target units and the enabled status"""
        enabled: Dict[str, str] = {}
        targets: Dict[str, Optional[str]] = {}
        for target, filepath in self.unitfiles.each_target_file():
            logg.info("target %s", filepath)
            targets[target] = filepath
            enabled[target] = "static"
        for unit in _all_common_targets:
            targets[unit] = None
            enabled[unit] = "static"
            if unit in _all_common_enabled:
                enabled[unit] = "enabled"
            if unit in _all_common_disabled:
                enabled[unit] = "disabled"
        return [(unit, enabled[unit]) for unit in sorted(targets)]
    def list_service_unit_basics(self) -> List[Tuple[str, str, str]]:
        """ show all the basic loading state of services """
        return self.unitfiles.list_all()
    def list_unit_files_modules(self, *modules: str) -> List[Tuple[str, str]]: # -> [ (unit,enabled) ]
        """ list-unit-files [PATTERN]... -- List installed unit files
        List installed unit files and their enablement state (as reported
        by is-enabled). If one or more PATTERNs are specified, only units
        whose filename (just the last component of the path) matches one of
        them are shown. This command reacts to limitations of --type being
        --type=service or --type=target (and --now for some basics)."""
        result: List[Tuple[str, str]] = []
        if self._now:
            basics = self.list_service_unit_basics()
            result = [(name, sysv + " " + filename) for name, sysv, filename in basics]
        elif self._only_type:
            if "target" in self._only_type:
                result = self.list_target_unit_files()
            if "service" in self._only_type:
                result = self.list_service_unit_files()
        else:
            result = self.list_target_unit_files()
            result += self.list_service_unit_files(*modules)
        if self._no_legend:
            return result
        found = "%s unit files listed." % len(result)
        return [("UNIT FILE", "STATE")] + result + [("", ""), (found, "")]
    ##
    ##
    def read_pid_file(self, pid_file: str, default: Optional[int] = None) -> Optional[int]:
        pid = default
        if not pid_file:
            return default
        if not os.path.isfile(pid_file):
            return default
        if self.truncate_old(pid_file):
            return default
        try:
            # some pid-files from applications contain multiple lines
            with open(pid_file) as f:
                for line in f:
                    if line.strip():
                        pid = to_intN(line.strip())
                        break
        except (OSError, ValueError) as e:
            logg.warning("bad read of pid file '%s' >> %s", pid_file, e)
        return pid
    def wait_pid_file(self, pid_file: str, timeout: Optional[int] = None) -> Optional[int]: # -> pid?
        """ wait some seconds for the pid file to appear and return the pid """
        timeout = int(timeout or (DefaultTimeoutStartSec/2))
        timeout = max(timeout, (MinimumTimeoutStartSec))
        dirpath = os.path.dirname(os.path.abspath(pid_file))
        for attempt in range(timeout):
            logg.debug("%s wait pid file %s", delayed(attempt), pid_file)
            if not os.path.isdir(dirpath):
                time.sleep(1) # until TimeoutStartSec/2
                continue
            pid = self.read_pid_file(pid_file)
            if not pid:
                time.sleep(1) # until TimeoutStartSec/2
                continue
            if not pid_exists(pid):
                time.sleep(1) # until TimeoutStartSec/2
                continue
            return pid
        return None
    def get_status_pid_file(self, unit: str) -> str:
        """ actual file path of pid file (internal) """
        conf = self.unitfiles.get_conf(unit)
        return self.pid_file_from(conf) or self.get_status_file_from(conf)
    def pid_file_from(self, conf: SystemctlConf, default: str = "") -> str:
        """ get the specified pid file path (not a computed default) """
        pid_file = self.get_pid_file(conf) or default
        return os_path(self._root, self.unitfiles.expand_special(pid_file, conf))
    def get_pid_file(self, conf: SystemctlConf, default: Optional[str] = None) -> str:
        return conf.get(Service, "PIDFile", default)
    def read_mainpid_from(self, conf: SystemctlConf, default: Optional[int] = None) -> Optional[int]:
        """ MAINPID is either the PIDFile content written from the application
            or it is the value in the status file written by this systemctl.py code """
        pid_file = self.pid_file_from(conf)
        if pid_file:
            return self.read_pid_file(pid_file, default)
        status = self.read_status_from(conf)
        if "MainPID" in status:
            return to_intN(status["MainPID"], default)
        return default
    def clean_pid_file_from(self, conf: SystemctlConf) -> None:
        pid_file = self.pid_file_from(conf)
        if pid_file and os.path.isfile(pid_file):
            try:
                os.remove(pid_file)
            except OSError as e:
                logg.warning("while rm %s >> %s", pid_file, e)
        self.write_status_from(conf, MainPID=None)
    def get_status_file(self, unit: str) -> str: # for testing
        conf = self.unitfiles.get_conf(unit)
        return self.get_status_file_from(conf)
    def get_status_file_from(self, conf: SystemctlConf, default: Optional[str] = None) -> str:
        status_file = self.get_StatusFile(conf)
        # this not a real setting, but do the expand_special anyway
        return os_path(self._root, self.unitfiles.expand_special(status_file, conf))
    def get_StatusFile(self, conf: SystemctlConf, default: Optional[str] = None) -> str: # -> text
        """ file where to store a status mark """
        status_file = conf.get(Service, "StatusFile", default)
        if status_file:
            return status_file
        root = conf.root_mode()
        folder = get_PID_DIR(root)
        name = "%s.status" % conf.name()
        return os.path.join(folder, name)
    def clean_status_from(self, conf: SystemctlConf) -> None:
        status_file = self.get_status_file_from(conf)
        if os.path.exists(status_file):
            os.remove(status_file)
        conf.status = {}
    def write_status_from(self, conf: SystemctlConf, **status: Union[str, int, None]) -> bool: # -> bool(written)
        """ if a status_file is known then path is created and the
            give status is written as the only content. """
        status_file = self.get_status_file_from(conf)
        # if not status_file:
        #     return False
        dirpath = os.path.dirname(os.path.abspath(status_file))
        if not os.path.isdir(dirpath):
            os.makedirs(dirpath)
        if conf.status is None:
            conf.status = self.read_status_from(conf)
        if TRUE:
            for key in sorted(status.keys()):
                value = status[key]
                if key.upper() == "AS":
                    key = "ActiveState"
                if key.upper() == "EXIT":
                    key = "ExecMainCode"
                if value is None:
                    try: del conf.status[key]
                    except KeyError: pass
                else:
                    conf.status[key] = strE(value)
        try:
            with open(status_file, "w") as f:
                for key in sorted(conf.status):
                    value = conf.status[key]
                    if key == "MainPID" and str(value) == "0":
                        logg.warning("[status] ignore writing MainPID=0")
                        continue
                    content = F"{key}={str(value)}\n"
                    logg.debug("[status] writing to %s\n\t%s", status_file, content.strip())
                    f.write(content)
        except IOError as e:
            logg.error("[status] writing STATUS %s >> %s\n\t to status file %s", status, e, status_file)
        return True
    def read_status_from(self, conf: SystemctlConf) -> Dict[str, str]:
        status_file = self.get_status_file_from(conf)
        status: Dict[str, str] = {}
        # if not status_file:
        #   return status
        if not os.path.isfile(status_file):
            logg.log(DEBUG_STATUS, "[status] no status file: %s\n returning %s", status_file, status)
            return status
        if self.truncate_old(status_file):
            logg.log(DEBUG_STATUS, "[status] old status file: %s\n returning %s", status_file, status)
            return status
        try:
            logg.log(DEBUG_STATUS, "reading %s", status_file)
            with open(status_file) as f:
                for line in f:
                    if line.strip():
                        m = re.match(r"(\w+)[:=](.*)", line)
                        if m:
                            key, value = m.group(1), m.group(2)
                            if key.strip():
                                status[key.strip()] = value.strip()
                        else:  # pragma: no cover
                            logg.warning("[status] ignored %s", line.strip())
        except (OSError, ValueError) as e:
            logg.warning("[status] bad read of status file '%s' >> %s", status_file, e)
        return status
    def get_status_from(self, conf: SystemctlConf, name: str, default: Optional[str] = None) -> Optional[str]:
        if conf.status is None:
            conf.status = self.read_status_from(conf)
        return conf.status.get(name, default)
    def set_status_from(self, conf: SystemctlConf, name: str, value: Optional[str]) -> None:
        if conf.status is None:
            conf.status = self.read_status_from(conf)
        if value is None:
            try: del conf.status[name]
            except KeyError: pass
        else:
            conf.status[name] = value
    #
    def get_boottime(self) -> float:
        """ detects the boot time of the container - in general the start time of PID 1 """
        if self._boottime is None:
            self._boottime = self.get_boottime_from_proc()
        assert self._boottime is not None
        return self._boottime
    def get_boottime_from_proc(self) -> float:
        """ detects the latest boot time by looking at the start time of available process"""
        pid1 = BOOT_PID_MIN or 0
        pid_max = BOOT_PID_MAX
        if pid_max < 0:
            pid_max = pid1 - pid_max
        for pid in range(pid1, pid_max):
            proc = _proc_pid_stat.format(**locals())
            try:
                if os.path.exists(proc):
                    # return os.path.getmtime(proc) # did sometimes change
                    return self.path_proc_started(proc)
            except OSError as e: # pragma: no cover
                logg.warning("boottime - could not access %s >> %s", proc, e)
        logg.log(DEBUG_BOOTTIME, " boottime from the oldest entry in /proc [nothing in %s..%s]", pid1, pid_max)
        return self.get_boottime_from_old_proc()
    def get_boottime_from_old_proc(self) -> float:
        booted = time.time()
        for pid in os.listdir(_proc_pid_dir):
            proc = _proc_pid_stat.format(**locals())
            try:
                if os.path.exists(proc):
                    # ctime = os.path.getmtime(proc)
                    ctime = self.path_proc_started(proc)
                    if ctime < booted:
                        booted = ctime
            except OSError as e: # pragma: no cover
                logg.warning("could not access %s >> %s", proc, e)
        return booted

    # Use uptime, time process running in ticks, and current time to determine process boot time
    # You can't use the modified timestamp of the status file because it isn't static.
    # ... using clock ticks it is known to be a linear time on Linux
    def path_proc_started(self, proc: str) -> float:
        # get time process started after boot in clock ticks
        with open(proc) as file_stat:
            data_stat = file_stat.readline()
        file_stat.close()
        stat_data = data_stat.split()
        started_ticks = stat_data[21]
        # man proc(5): "(22) starttime = The time the process started after system boot."
        #    ".. the value is expressed in clock ticks (divide by sysconf(_SC_CLK_TCK))."
        # NOTE: for containers the start time is related to the boot time of host system.

        clkTickInt = os.sysconf_names['SC_CLK_TCK']
        clockTicksPerSec = os.sysconf(clkTickInt)
        started_secs = float(started_ticks) / clockTicksPerSec
        logg.log(DEBUG_BOOTTIME, "  BOOT .. Proc started time:  %.3f (%s)", started_secs, proc)
        # this value is the start time from the host system

        # Variant 1:
        system_uptime = _proc_sys_uptime
        with open(system_uptime, "rb") as file_uptime:
            data_uptime = file_uptime.readline()
        file_uptime.close()
        uptime_data = data_uptime.decode().split()
        uptime_secs = float(uptime_data[0])
        logg.log(DEBUG_BOOTTIME, "  BOOT 1. System uptime secs: %.3f (%s)", uptime_secs, system_uptime)

        # get time now
        now = time.time()
        started_time = now - (uptime_secs - started_secs)
        logg.log(DEBUG_BOOTTIME, "  BOOT 1. Proc has been running since: %s", datetime.datetime.fromtimestamp(started_time))

        # Variant 2:
        system_stat = _proc_sys_stat
        system_btime = 0.
        with open(system_stat, "rb") as f:
            for line in f:
                assert isinstance(line, bytes)
                if line.startswith(b"btime"):
                    system_btime = float(line.decode().split()[1])
        logg.log(DEBUG_BOOTTIME, "  BOOT 2. System btime secs: %.3f (%s)", system_btime, system_stat)

        started_btime = system_btime + started_secs
        logg.log(DEBUG_BOOTTIME, "  BOOT 2. Proc has been running since: %s", datetime.datetime.fromtimestamp(started_btime))

        # return started_time
        return started_btime

    def get_filetime(self, filename: str) -> float:
        return os.path.getmtime(filename)
    def truncate_old(self, filename: str) -> bool:
        filetime = self.get_filetime(filename)
        boottime = self.get_boottime()
        if filetime >= boottime:
            logg.log(DEBUG_BOOTTIME, "  file time: %s (%s)", datetime.datetime.fromtimestamp(filetime), o22(filename))
            logg.log(DEBUG_BOOTTIME, "  boot time: %s (%s)", datetime.datetime.fromtimestamp(boottime), "status modified later")
            return False # OK
        try:
            logg.log(DEBUG_BOOTTIME, "  file time: %s (%s)", datetime.datetime.fromtimestamp(filetime), o22(filename))
            logg.log(DEBUG_BOOTTIME, "  boot time: %s (%s)", datetime.datetime.fromtimestamp(boottime), "status TRUNCATED NOW")
            shutil_truncate(filename)
        except OSError as e:
            logg.warning("while truncating >> %s", e)
        return True # truncated
    def getsize(self, filename: str) -> int:
        if filename is None: # pragma: no cover (is never null)
            return 0
        if not os.path.isfile(filename):
            return 0
        if self.truncate_old(filename):
            return 0
        try:
            return os.path.getsize(filename)
        except OSError as e:
            logg.warning("while reading file size >> %s\n of %s", e, filename)
            return 0
    #
    def command_of_unit(self, unit: str) -> Union[None, List[str]]:
        """ command [UNIT]. -- show service settings (experimental)
            or use -p VarName to show another property than 'ExecStart' """
        found: List[str]
        conf = self.unitfiles.load_conf(unit)
        if conf is None:
            logg.error("Unit %s not found.", unit)
            self.error |= NOT_FOUND
            return None
        if self._only_property:
            found = []
            for prop in self._only_property:
                found += conf.getlist(Service, prop)
            return found
        return conf.getlist(Service, "ExecStart")
    def environment_of_unit(self, unit: str) -> Union[None, Dict[str, str]]:
        """ environment [UNIT]. -- show environment parts """
        conf = self.unitfiles.load_conf(unit)
        if conf is None:
            logg.error("Unit %s not found.", unit)
            self.error |= NOT_FOUND
            return None
        return self.unitfiles.get_env(conf)
    def system_exec_env(self) -> List[str]:
        """ show-environment -- show init environment parts """
        return list(self.each_system_exec_env({}))
    def each_system_exec_env(self, env: Dict[str, str]) -> Iterator[str]:
        """ show init environment parts """
        values = self.extend_exec_env(env)
        for name in sorted(values):
            yield "%s=%s" %(name, values[name])
    def remove_service_directories(self, conf: SystemctlConf, section: str = Service) -> bool:
        env: Dict[str, str]
        ok = True
        nameRuntimeDirectory = self.unitfiles.get_RuntimeDirectory(conf, section)
        keepRuntimeDirectory = self.unitfiles.get_RuntimeDirectoryPreserve(conf, section)
        if not keepRuntimeDirectory:
            root = conf.root_mode()
            for name in nameRuntimeDirectory.split(" "):
                if not name.strip():
                    continue
                RUN = get_RUNTIME_DIR(root)
                path = os.path.join(RUN, name)
                dirpath = os_path(self._root, path)
                ok = self.do_rm_tree(dirpath) and ok
                if RUN == "/run":
                    for var_run in ("/var/run", "/tmp/run"):
                        if os.path.isdir(var_run):
                            var_path = os.path.join(var_run, name)
                            var_dirpath = os_path(self._root, var_path)
                            self.do_rm_tree(var_dirpath)
        if not ok:
            logg.debug("could not fully remove service directory %s", path)
        return ok
    def do_rm_tree(self, path: str) -> bool:
        ok = True
        if os.path.isdir(path):
            for dirpath, dirnames, filenames in os.walk(path, topdown=False):
                for item in filenames:
                    filepath = os.path.join(dirpath, item)
                    try:
                        os.remove(filepath)
                    except OSError as e: # pragma: no cover
                        logg.debug("not removed file: %s >> %s", filepath, e)
                        ok = False
                for item in dirnames:
                    dir_path = os.path.join(dirpath, item)
                    try:
                        os.rmdir(dir_path)
                    except OSError as e: # pragma: no cover
                        logg.debug("not removed dir: %s >> %s", dir_path, e)
                        ok = False
            try:
                os.rmdir(path)
            except OSError as e:
                logg.debug("not removed top dir: %s >> %s", path, e)
                ok = False # pragma: no cover
        logg.debug("%s rm_tree %s", ok and "done" or "fail", path)
        return ok
    def clean_service_directories(self, conf: SystemctlConf, which: str = NIX) -> bool:
        ok = True
        section = self.get_unit_section_from(conf)
        nameRuntimeDirectory = self.unitfiles.get_RuntimeDirectory(conf, section)
        nameStateDirectory = self.unitfiles.get_StateDirectory(conf, section)
        nameCacheDirectory = self.unitfiles.get_CacheDirectory(conf, section)
        nameLogsDirectory = self.unitfiles.get_LogsDirectory(conf, section)
        nameConfigurationDirectory = self.unitfiles.get_ConfigurationDirectory(conf, section)
        root = conf.root_mode()
        for name in nameRuntimeDirectory.split(" "):
            if not name.strip():
                continue
            RUN = get_RUNTIME_DIR(root)
            path = os.path.join(RUN, name)
            if which in ["all", "runtime", ""]:
                dirpath = os_path(self._root, path)
                ok = self.do_rm_tree(dirpath) and ok
                if RUN == "/run":
                    for var_run in ("/var/run", "/tmp/run"):
                        var_path = os.path.join(var_run, name)
                        var_dirpath = os_path(self._root, var_path)
                        self.do_rm_tree(var_dirpath)
        for name in nameStateDirectory.split(" "):
            if not name.strip():
                continue
            DAT = get_VARLIB_HOME(root)
            path = os.path.join(DAT, name)
            if which in ["all", "state"]:
                dirpath = os_path(self._root, path)
                ok = self.do_rm_tree(dirpath) and ok
        for name in nameCacheDirectory.split(" "):
            if not name.strip():
                continue
            CACHE = get_CACHE_HOME(root)
            path = os.path.join(CACHE, name)
            if which in ["all", "cache", ""]:
                dirpath = os_path(self._root, path)
                ok = self.do_rm_tree(dirpath) and ok
        for name in nameLogsDirectory.split(" "):
            if not name.strip():
                continue
            LOGS = get_LOG_DIR(root)
            path = os.path.join(LOGS, name)
            if which in ["all", "logs"]:
                dirpath = os_path(self._root, path)
                ok = self.do_rm_tree(dirpath) and ok
        for name in nameConfigurationDirectory.split(" "):
            if not name.strip():
                continue
            CONFIG = get_CONFIG_HOME(root)
            path = os.path.join(CONFIG, name)
            if which in ["all", "configuration", ""]:
                dirpath = os_path(self._root, path)
                ok = self.do_rm_tree(dirpath) and ok
        return ok
    def env_service_directories(self, conf: SystemctlConf) -> Dict[str, str]:
        envs = {}
        section = self.get_unit_section_from(conf)
        nameRuntimeDirectory = self.unitfiles.get_RuntimeDirectory(conf, section)
        nameStateDirectory = self.unitfiles.get_StateDirectory(conf, section)
        nameCacheDirectory = self.unitfiles.get_CacheDirectory(conf, section)
        nameLogsDirectory = self.unitfiles.get_LogsDirectory(conf, section)
        nameConfigurationDirectory = self.unitfiles.get_ConfigurationDirectory(conf, section)
        root = conf.root_mode()
        for name in nameRuntimeDirectory.split(" "):
            if not name.strip():
                continue
            RUN = get_RUNTIME_DIR(root)
            path = os.path.join(RUN, name)
            envs["RUNTIME_DIRECTORY"] = path
        for name in nameStateDirectory.split(" "):
            if not name.strip():
                continue
            DAT = get_VARLIB_HOME(root)
            path = os.path.join(DAT, name)
            envs["STATE_DIRECTORY"] = path
        for name in nameCacheDirectory.split(" "):
            if not name.strip():
                continue
            CACHE = get_CACHE_HOME(root)
            path = os.path.join(CACHE, name)
            envs["CACHE_DIRECTORY"] = path
        for name in nameLogsDirectory.split(" "):
            if not name.strip():
                continue
            LOGS = get_LOG_DIR(root)
            path = os.path.join(LOGS, name)
            envs["LOGS_DIRECTORY"] = path
        for name in nameConfigurationDirectory.split(" "):
            if not name.strip():
                continue
            CONFIG = get_CONFIG_HOME(root)
            path = os.path.join(CONFIG, name)
            envs["CONFIGURATION_DIRECTORY"] = path
        return envs
    def create_service_directories(self, conf: SystemctlConf) -> Dict[str, str]:
        envs = {}
        section = self.get_unit_section_from(conf)
        nameRuntimeDirectory = self.unitfiles.get_RuntimeDirectory(conf, section)
        modeRuntimeDirectory = self.unitfiles.get_RuntimeDirectoryMode(conf, section)
        nameStateDirectory = self.unitfiles.get_StateDirectory(conf, section)
        modeStateDirectory = self.unitfiles.get_StateDirectoryMode(conf, section)
        nameCacheDirectory = self.unitfiles.get_CacheDirectory(conf, section)
        modeCacheDirectory = self.unitfiles.get_CacheDirectoryMode(conf, section)
        nameLogsDirectory = self.unitfiles.get_LogsDirectory(conf, section)
        modeLogsDirectory = self.unitfiles.get_LogsDirectoryMode(conf, section)
        nameConfigurationDirectory = self.unitfiles.get_ConfigurationDirectory(conf, section)
        modeConfigurationDirectory = self.unitfiles.get_ConfigurationDirectoryMode(conf, section)
        root = conf.root_mode()
        user = self.unitfiles.get_User(conf)
        group = self.unitfiles.get_Group(conf)
        for name in nameRuntimeDirectory.split(" "):
            if not name.strip():
                continue
            RUN = get_RUNTIME_DIR(root)
            path = os.path.join(RUN, name)
            logg.debug("RuntimeDirectory %s", path)
            self.make_service_directory(path, modeRuntimeDirectory)
            self.chown_service_directory(path, user, group)
            envs["RUNTIME_DIRECTORY"] = path
            if RUN == "/run":
                for var_run in ("/var/run", "/tmp/run"):
                    if os.path.isdir(var_run):
                        var_path = os.path.join(var_run, name)
                        var_dirpath = os_path(self._root, var_path)
                        if os.path.isdir(var_dirpath):
                            if not os.path.islink(var_dirpath):
                                logg.debug("not a symlink: %s", var_dirpath)
                            continue
                        dirpath = os_path(self._root, path)
                        basepath = os.path.dirname(var_dirpath)
                        if not os.path.isdir(basepath):
                            os.makedirs(basepath)
                        try:
                            os.symlink(dirpath, var_dirpath)
                        except OSError as e:
                            logg.debug("var symlink %s >> %s", var_dirpath, e)
        for name in nameStateDirectory.split(" "):
            if not name.strip():
                continue
            DAT = get_VARLIB_HOME(root)
            path = os.path.join(DAT, name)
            logg.debug("StateDirectory %s", path)
            self.make_service_directory(path, modeStateDirectory)
            self.chown_service_directory(path, user, group)
            envs["STATE_DIRECTORY"] = path
        for name in nameCacheDirectory.split(" "):
            if not name.strip():
                continue
            CACHE = get_CACHE_HOME(root)
            path = os.path.join(CACHE, name)
            logg.debug("CacheDirectory %s", path)
            self.make_service_directory(path, modeCacheDirectory)
            self.chown_service_directory(path, user, group)
            envs["CACHE_DIRECTORY"] = path
        for name in nameLogsDirectory.split(" "):
            if not name.strip():
                continue
            LOGS = get_LOG_DIR(root)
            path = os.path.join(LOGS, name)
            logg.debug("LogsDirectory %s", path)
            self.make_service_directory(path, modeLogsDirectory)
            self.chown_service_directory(path, user, group)
            envs["LOGS_DIRECTORY"] = path
        for name in nameConfigurationDirectory.split(" "):
            if not name.strip():
                continue
            CONFIG = get_CONFIG_HOME(root)
            path = os.path.join(CONFIG, name)
            logg.debug("ConfigurationDirectory %s", path)
            self.make_service_directory(path, modeConfigurationDirectory)
            # not done according the standard
            # self.chown_service_directory(path, user, group)
            envs["CONFIGURATION_DIRECTORY"] = path
        return envs
    def make_service_directory(self, path: str, mode: str) -> bool:
        ok = True
        dirpath = os_path(self._root, path)
        if not os.path.isdir(dirpath):
            try:
                os.makedirs(dirpath)
                logg.info("created directory path: %s", dirpath)
            except OSError as e: # pragma: no cover
                logg.debug("errors directory path: %s >> %s", dirpath, e)
                ok = False
            filemode = int_mode(mode)
            if filemode:
                try:
                    os.chmod(dirpath, filemode)
                except OSError as e: # pragma: no cover
                    logg.debug("errors directory path: %s >> %s", dirpath, e)
                    ok = False
        else:
            logg.debug("path did already exist: %s", dirpath)
        if not ok:
            logg.debug("could not fully create service directory %s", path)
        return ok
    def chown_service_directory(self, path: str, user: Optional[str], group: Optional[str]) -> bool:
        # the standard defines an optimization so that if the parent
        # directory does have the correct user and group then there
        # is no other chown on files and subdirectories to be done.
        dirpath = os_path(self._root, path)
        if not os.path.isdir(dirpath):
            logg.debug("chown did not find %s", dirpath)
            return True
        if user or group:
            st = os.stat(dirpath)
            st_user = pwd.getpwuid(st.st_uid).pw_name
            st_group = grp.getgrgid(st.st_gid).gr_name
            change = False
            if user and (user.strip() != st_user and user.strip() != str(st.st_uid)):
                change = True
            if group and (group.strip() != st_group and group.strip() != str(st.st_gid)):
                change = True
            if change:
                logg.debug("do chown %s", dirpath)
                try:
                    ok = self.do_chown_tree(dirpath, user, group)
                    logg.info("changed %s:%s %s", user, group, ok)
                    return ok
                except OSError as e:
                    logg.info("oops %s >> %s", dirpath, e)
            else:
                logg.debug("untouched %s", dirpath)
        return True
    def do_chown_tree(self, path: str, user: Optional[str], group: Optional[str]) -> bool:
        ok = True
        uid, gid = -1, -1
        if user:
            uid = pwd.getpwnam(user).pw_uid
            gid = pwd.getpwnam(user).pw_gid
        if group:
            gid = grp.getgrnam(group).gr_gid
        for dirpath, dirnames, filenames in os.walk(path, topdown=False):
            for item in filenames:
                filepath = os.path.join(dirpath, item)
                try:
                    os.chown(filepath, uid, gid)
                except OSError as e: # pragma: no cover
                    logg.debug("could not set %s:%s on %s >> %s", user, group, filepath, e)
                    ok = False
            for item in dirnames:
                dir_path = os.path.join(dirpath, item)
                try:
                    os.chown(dir_path, uid, gid)
                except OSError as e: # pragma: no cover
                    logg.debug("could not set %s:%s on %s >> %s", user, group, dir_path, e)
                    ok = False
        try:
            os.chown(path, uid, gid)
        except OSError as e: # pragma: no cover
            logg.debug("could not set %s:%s on %s >> %s", user, group, path, e)
            ok = False
        if not ok:
            logg.debug("could not chown %s:%s service directory %s", user, group, path)
        return ok
    def clean_modules(self, *modules: str) -> bool:
        """ clean [UNIT]... -- remove the state directories
        /// it recognizes --what=all or any of configuration, state, cache, logs, runtime
            while an empty value (the default) removes cache and runtime directories"""
        missing: List[str] = []
        units: List[str] = []
        for module in modules:
            matched = self.unitfiles.match_units(to_list(module))
            if not matched:
                missing.append(unit_of(module))
                continue
            for unit in matched:
                if unit not in units:
                    units += [unit]
        lines = _log_lines
        follow = _force
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            self.error |= NOT_FOUND
        ok = self.clean_units(units)
        return ok and not missing
    def clean_units(self, units: List[str], what: str = NIX) -> bool:
        if not what:
            what = self._only_what[0]
        ok = True
        for unit in units:
            ok = self.clean_unit(unit, what) and ok
        return ok
    def clean_unit(self, unit: str, what: str = NIX) -> bool:
        conf = self.unitfiles.load_conf(unit)
        if not conf:
            return False
        return self.clean_unit_from(conf, what)
    def clean_unit_from(self, conf: SystemctlConf, what: str) -> bool:
        if self.is_active_from(conf):
            logg.warning("can not clean active unit: %s", conf.name())
            return False
        return self.clean_service_directories(conf, what)
    def log_modules(self, *modules: str) -> bool:
        """ logs [UNIT]... -- start 'less' on the log files for the services
        /// use '-f' to follow and '-n lines' to limit output using 'tail',
            using '--no-pager' just does a full 'cat'"""
        missing: List[str] = []
        units: List[str] = []
        for module in modules:
            matched = self.unitfiles.match_units(to_list(module))
            if not matched:
                missing.append(unit_of(module))
                continue
            for unit in matched:
                if unit not in units:
                    units += [unit]
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            self.error |= NOT_FOUND
        lines = _log_lines
        follow = _force
        result = self.log_units(units, lines, follow)
        if result:
            self.error = result
            return False
        return not missing
    def log_units(self, units: List[str], lines: Optional[int] = None, follow: bool = False) -> int:
        result = 0
        for unit in self.unitfiles.sorted_after(units):
            exitcode = self.log_unit(unit, lines, follow)
            if exitcode < 0:
                return exitcode
            if exitcode > result:
                result = exitcode
        return result
    def log_unit(self, unit: str, lines: Optional[int] = None, follow: bool = False) -> int:
        conf = self.unitfiles.load_conf(unit)
        if not conf:
            return -1
        return self.journal.log_unit_from(conf, lines, follow)
    def chdir_workingdir(self, conf: SystemctlConf) -> Union[str, bool, None]:
        """ if specified then change the working directory """
        # the original systemd will start in '/' even if User= is given
        if self._root:
            os.chdir(self._root)
        workingdir = self.unitfiles.get_WorkingDirectory(conf)
        mode, workingdir = load_path(workingdir)
        if workingdir:
            into = os_path(self._root, self.unitfiles.expand_special(workingdir, conf))
            try:
                logg.debug("chdir workingdir '%s'", into)
                os.chdir(into)
                return False
            except OSError as e:
                if mode.check:
                    logg.error("chdir workingdir '%s' >> %s", into, e)
                    return into
                else:
                    logg.debug("chdir workingdir '%s' >> %s", into, e)
                    return None
        return None
    class NotifySocket(NamedTuple):
        socket: socket.socket
        socketfile: str
    def get_notify_socket_from(self, conf: SystemctlConf, socketfile: Optional[str] = None, debug: bool = False) -> str:
        """ creates a notify-socket for the (non-privileged) user """
        notify_socket_folder = expand_path(_notify_socket_folder, conf.root_mode())
        notify_folder = os_path(self._root, notify_socket_folder)
        notify_name = "notify." + str(conf.name() or "systemctl")
        notify_socket = os.path.join(notify_folder, notify_name)
        socketfile = socketfile or notify_socket
        if len(socketfile) > 100:
            # occurs during testsuite.py for ~user/test.tmp/root path
            if debug:
                logg.debug("https://unix.stackexchange.com/questions/367008/%s",
                           "why-is-socket-path-length-limited-to-a-hundred-chars")
                logg.debug("old notify socketfile (%s) = %s", len(socketfile), socketfile)
            notify_name44 = o44(notify_name)
            notify_name77 = o77(notify_name)
            socketfile = os.path.join(notify_folder, notify_name77)
            if len(socketfile) > 100:
                socketfile = os.path.join(notify_folder, notify_name44)
            pref = "zz.%i.%s" % (get_USER_ID(), o22(os.path.basename(notify_socket_folder)))
            if len(socketfile) > 100:
                socketfile = os.path.join(get_TMP(), pref, notify_name)
            if len(socketfile) > 100:
                socketfile = os.path.join(get_TMP(), pref, notify_name77)
            if len(socketfile) > 100: # pragma: no cover
                socketfile = os.path.join(get_TMP(), pref, notify_name44)
            if len(socketfile) > 100: # pragma: no cover
                socketfile = os.path.join(get_TMP(), notify_name44)
            if debug:
                logg.info("new notify socketfile (%s) = %s", len(socketfile), socketfile)
        return socketfile
    def notify_socket_from(self, conf: SystemctlConf, socketfile: Optional[str] = None) -> NotifySocket:
        socketfile = self.get_notify_socket_from(conf, socketfile, debug=True)
        try:
            if not os.path.isdir(os.path.dirname(socketfile)):
                os.makedirs(os.path.dirname(socketfile))
            if os.path.exists(socketfile):
                os.unlink(socketfile)
        except OSError as e:
            logg.warning("error %s >> %s", socketfile, e)
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        sock.bind(socketfile)
        os.chmod(socketfile, 0o777) # the service my run under some User=setting
        return Systemctl.NotifySocket(sock, socketfile)
    def read_notify_socket(self, notify: NotifySocket, timeout: float) -> str:
        notify.socket.settimeout(timeout or DefaultMaximumTimeout)
        result = ""
        try:
            data, addr = notify.socket.recvfrom(4096)
            assert isinstance(data, bytes)
            if data:
                result = data.decode("utf-8")
                result_txt = result.replace("\n", "|")
                result_len = len(result)
                logg.debug("read_notify_socket(%s):%s", result_len, result_txt)
        except socket.timeout as e:
            if timeout > 2:
                logg.debug("socket.timeout >> %s", e)
        return result
    def wait_notify_socket(self, notify: NotifySocket, timeout: float, pid: Optional[int] = None, pid_file: Optional[str] = None) -> Dict[str, str]:
        if not os.path.exists(notify.socketfile):
            logg.info("no $NOTIFY_SOCKET exists")
            return {}
        #
        lapseTimeout = max(3, int(timeout / 100))
        mainpidTimeout = lapseTimeout # Apache sends READY before MAINPID
        status = ""
        logg.info("wait $NOTIFY_SOCKET, timeout %s (lapse %s)", timeout, lapseTimeout)
        waiting = " ---"
        results: Dict[str, str] = {}
        for attempt in range(int(timeout)+1):
            if pid and not self.is_active_pid(pid):
                logg.info("seen dead PID %s", pid)
                return results
            if not attempt: # first one
                time.sleep(1) # until TimeoutStartSec
                continue
            result = self.read_notify_socket(notify, 1) # sleep max 1 second
            for line in result.splitlines():
                # for name, value in self.read_env_part(line)
                if "=" not in line:
                    continue
                name, value = line.split("=", 1)
                results[name] = value
                if name in ["STATUS", "ACTIVESTATE", "MAINPID", "READY"]:
                    hint="seen notify %s     " % (waiting)
                    logg.debug("%s :%s=%s", hint, name, value)
            if status != results.get("STATUS", ""):
                mainpidTimeout = lapseTimeout
                status = results.get("STATUS", "")
            if "READY" not in results:
                time.sleep(1) # until TimeoutStart
                continue
            if "MAINPID" not in results and not pid_file:
                mainpidTimeout -= 1
                if mainpidTimeout > 0:
                    waiting = "%4i" % (-mainpidTimeout)
                    time.sleep(1) # until TimeoutStart
                    continue
            break # READY and MAINPID
        if "READY" not in results:
            logg.info(".... timeout while waiting for 'READY=1' status on $NOTIFY_SOCKET")
        elif "MAINPID" not in results:
            logg.info(".... seen 'READY=1' but no MAINPID update status on $NOTIFY_SOCKET")
        logg.debug("notify = %s", results)
        try:
            notify.socket.close()
        except OSError as e:
            logg.debug("socket.close >> %s", e)
        return results
    def start_modules(self, *modules: str) -> bool:
        """ start [UNIT]... -- start these units
        /// SPECIAL: with --now or --init it will
            run the init-loop and stop the units afterwards """
        missing: List[str] = []
        units: List[str] = []
        for module in modules:
            matched = self.unitfiles.match_units(to_list(module))
            if not matched:
                missing.append(unit_of(module))
                continue
            for unit in matched:
                if unit not in units:
                    units += [unit]
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            self.error |= NOT_FOUND
        init = self._now or self.init_mode
        return self.start_units(units, init) and not missing
    def start_units(self, units: List[str], init: Optional[int] = None) -> bool:
        """ fails if any unit does not start
        /// SPECIAL: may run the init-loop and
            stop the named units afterwards """
        self.wait_system()
        done = True
        started_units = []
        for unit in self.unitfiles.sorted_after(units):
            started_units.append(unit)
            if not self.start_unit(unit):
                done = False
        if init:
            logg.info("init-loop start")
            sig = self.init_loop_until_stop(started_units)
            logg.info("init-loop %s", sig)
            for unit in reversed(started_units):
                self.stop_unit(unit)
        return done
    def start_unit(self, unit: str) -> bool:
        conf = self.unitfiles.load_conf(unit)
        if conf is None:
            logg.debug("unit could not be loaded (%s)", unit)
            logg.error("Unit %s not found.", unit)
            return False
        if self.unitfiles.not_user_conf(conf):
            logg.error("Unit %s not for --user mode", unit)
            return False
        return self.start_unit_from(conf)
    def start_unit_from(self, conf: SystemctlConf) -> bool:
        if not conf:
            return False
        if self.unitfiles.syntax_check(conf) > 100:
            return False
        with waitlock(conf):
            logg.debug(" start unit %s => %s", conf.name(), strQ(conf.filename()))
            return self.do_start_unit_from(conf)
    def do_start_unit_from(self, conf: SystemctlConf) -> bool:
        blocked = self.unitfiles.check_env_conditions(conf, warning=logging.ERROR)
        if blocked:
            logg.error("%s: %s system conditions have failed: can not start", conf.name(), len(blocked))
            asserts = [cond for cond in blocked if cond.startswith("Assert")]
            if asserts:
                logg.error("Assertion failed on job for %s", conf.name())
                return False
            else: # original systemctl silently skips the unit without having them started
                logg.info("%s was skipped due to an unmet condition (%s)", conf.name(), " and ".join(blocked))
                return OK_CONDITION_FAILURE
        impossible = self.unitfiles.check_system_conditions(conf, warning=logging.ERROR)
        if impossible:
            logg.error("%s: %s system conditions have failed: can not start", conf.name(), len(impossible))
            asserts = [cond for cond in impossible if cond.startswith("Assert")]
            if asserts:
                logg.error("Assertion failed on job for %s", conf.name())
                return False
            else: # original systemctl silently skips the unit without having them started
                logg.info("%s was skipped due to an unmet condition (%s)", conf.name(), " and ".join(impossible))
                return OK_CONDITION_FAILURE
        missing = self.unitfiles.check_file_conditions(conf, warning=logging.ERROR)
        if missing:
            logg.error("%s: %s file conditions have failed: can not start", conf.name(), len(missing))
            asserts = [cond for cond in missing if cond.startswith("Assert")]
            if asserts:
                logg.error("Assertion failed on job for %s", conf.name())
                return False
            else: # original systemctl silently skips the unit without having them started
                logg.info("%s was skipped due to an unmet condition (%s)", conf.name(), " and ".join(missing))
                return OK_CONDITION_FAILURE
        if conf.name().endswith(".service"):
            return self.do_start_service_from(conf)
        elif conf.name().endswith(".socket"):
            return self.do_start_socket_from(conf)
        elif conf.name().endswith(".target"):
            return self.do_start_target_from(conf)
        else:
            logg.error("start not implemented for unit type: %s", conf.name())
            return False
    def do_start_service_from(self, conf: SystemctlConf) -> bool:
        timeout = self.unitfiles.get_TimeoutStartSec(conf)
        doRemainAfterExit = self.unitfiles.get_RemainAfterExit(conf)
        runs = conf.get(Service, "Type", "simple").lower()
        env = self.unitfiles.get_env(conf)
        if not self._quiet:
            okee = self.unitfiles.exec_check(conf, env, Service, "Exec") # all...
            if not okee and _no_reload:
                return False
        service_directories = self.create_service_directories(conf)
        env.update(service_directories) # atleast sshd did check for /run/sshd
        # for StopPost on failure:
        returncode = 0
        service_result = "success"
        if TRUE:
            if runs in ["simple", "exec", "forking", "notify", "idle"]:
                env["MAINPID"] = strE(self.read_mainpid_from(conf))
            for cmd in conf.getlist(Service, "ExecStartPre", []):
                exe, newcmd = self.unitfiles.expand_cmd(cmd, env, conf)
                logg.info(" pre-start %s", shell_cmd(newcmd))
                forkpid = os.fork()
                if not forkpid:
                    self.execve_from(conf, newcmd, env) # pragma: no cover
                run = subprocess_waitpid(forkpid)
                logg.debug(" pre-start done (%s) <-%s>",
                           run.returncode or "OK", run.signal or "")
                if run.returncode and exe.check:
                    logg.error("the ExecStartPre control process exited with error code")
                    active = "failed"
                    self.write_status_from(conf, AS=active)
                    if self._only_what[0] not in ["none", "keep"]:
                        self.remove_service_directories(conf) # cleanup that /run/sshd
                    return False
        if runs in ["oneshot"]:
            status_file = self.get_status_file_from(conf)
            if self.get_status_from(conf, "ActiveState", "unknown") == "active":
                logg.warning("the service was already up once")
                return True
            for cmd in conf.getlist(Service, "ExecStart", []):
                exe, newcmd = self.unitfiles.expand_cmd(cmd, env, conf)
                logg.info("%s start %s", runs, shell_cmd(newcmd))
                forkpid = os.fork()
                if not forkpid: # pragma: no cover
                    os.setsid() # detach child process from parent
                    self.execve_from(conf, newcmd, env)
                run = subprocess_waitpid(forkpid)
                if run.returncode and exe.check:
                    returncode = run.returncode
                    service_result = "failed"
                    logg.error("%s start %s (%s) <-%s>", runs, service_result,
                               run.returncode or "OK", run.signal or "")
                    break
                logg.info("%s start done (%s) <-%s>", runs,
                          run.returncode or "OK", run.signal or "")
            if TRUE:
                self.set_status_from(conf, "ExecMainCode", strE(returncode))
                active = returncode and "failed" or "active"
                self.write_status_from(conf, AS=active)
        elif runs in ["simple", "exec", "idle"]:
            status_file = self.get_status_file_from(conf)
            pid = self.read_mainpid_from(conf)
            if self.is_active_pid(pid):
                logg.warning("the service is already running on PID %s", pid)
                return True
            if doRemainAfterExit:
                logg.debug("%s RemainAfterExit -> AS=active", runs)
                self.write_status_from(conf, AS="active")
            cmdlist = conf.getlist(Service, "ExecStart", [])
            for idx, cmd in enumerate(cmdlist):
                logg.debug("ExecStart[%s]: %s", idx, cmd)
            for cmd in cmdlist:
                pid = self.read_mainpid_from(conf)
                env["MAINPID"] = strE(pid)
                exe, newcmd = self.unitfiles.expand_cmd(cmd, env, conf)
                logg.info("%s start %s", runs, shell_cmd(newcmd))
                forkpid = os.fork()
                if not forkpid: # pragma: no cover
                    os.setsid() # detach child process from parent
                    self.execve_from(conf, newcmd, env)
                self.write_status_from(conf, MainPID=forkpid)
                logg.info("%s started PID %s", runs, forkpid)
                env["MAINPID"] = strE(forkpid)
                time.sleep(MinimumYield)
                run = subprocess_testpid(forkpid)
                if run.returncode is not None:
                    logg.info("%s stopped PID %s (%s) <-%s>", runs, run.pid,
                              run.returncode or "OK", run.signal or "")
                    if doRemainAfterExit:
                        self.set_status_from(conf, "ExecMainCode", strE(run.returncode))
                        active = run.returncode and "failed" or "active"
                        self.write_status_from(conf, AS=active)
                    if run.returncode and exe.check:
                        service_result = "failed"
                        break
        elif runs in ["notify"]:
            # "notify" is the same as "simple" but we create a $NOTIFY_SOCKET
            # and wait for startup completion by checking the socket messages
            pid_file = self.pid_file_from(conf)
            pid = self.read_mainpid_from(conf)
            if self.is_active_pid(pid):
                logg.error("the service is already running on PID %s", pid)
                return False
            notify = self.notify_socket_from(conf)
            if notify:
                env["NOTIFY_SOCKET"] = notify.socketfile
                logg.debug("use NOTIFY_SOCKET=%s", notify.socketfile)
            if doRemainAfterExit:
                logg.debug("%s RemainAfterExit -> AS=active", runs)
                self.write_status_from(conf, AS="active")
            cmdlist = conf.getlist(Service, "ExecStart", [])
            for idx, cmd in enumerate(cmdlist):
                logg.debug("ExecStart[%s]: %s", idx, cmd)
            mainpid = None
            for cmd in cmdlist:
                mainpid = self.read_mainpid_from(conf)
                env["MAINPID"] = strE(mainpid)
                exe, newcmd = self.unitfiles.expand_cmd(cmd, env, conf)
                logg.info("%s start %s", runs, shell_cmd(newcmd))
                forkpid = os.fork()
                if not forkpid: # pragma: no cover
                    os.setsid() # detach child process from parent
                    self.execve_from(conf, newcmd, env)
                # via NOTIFY # self.write_status_from(conf, MainPID=forkpid)
                logg.info("%s started PID %s", runs, forkpid)
                mainpid = forkpid
                self.write_status_from(conf, MainPID=mainpid)
                env["MAINPID"] = strE(mainpid)
                time.sleep(MinimumYield)
                run = subprocess_testpid(forkpid)
                if run.returncode is not None:
                    logg.info("%s stopped PID %s (%s) <-%s>", runs, run.pid,
                              run.returncode or "OK", run.signal or "")
                    if doRemainAfterExit:
                        self.set_status_from(conf, "ExecMainCode", strE(run.returncode))
                        active = run.returncode and "failed" or "active"
                        self.write_status_from(conf, AS=active)
                    if run.returncode and exe.check:
                        service_result = "failed"
                        break
            if service_result in ["success"] and mainpid:
                logg.debug("okay, waiting on socket for %ss", timeout)
                results = self.wait_notify_socket(notify, timeout, mainpid, pid_file)
                if "MAINPID" in results:
                    new_pid = to_intN(results["MAINPID"])
                    if new_pid and new_pid != mainpid:
                        logg.info("NEW PID %s from sd_notify (was PID %s)", new_pid, mainpid)
                        self.write_status_from(conf, MainPID=new_pid)
                        mainpid = new_pid
                logg.info("%s start done %s", runs, mainpid)
                pid = self.read_mainpid_from(conf)
                if pid:
                    env["MAINPID"] = strE(pid)
                else:
                    service_result = "timeout" # "could not start service"
        elif runs in ["forking"]:
            pid_file = self.pid_file_from(conf)
            for cmd in conf.getlist(Service, "ExecStart", []):
                exe, newcmd = self.unitfiles.expand_cmd(cmd, env, conf)
                if not newcmd:
                    continue
                logg.info("%s start %s", runs, shell_cmd(newcmd))
                forkpid = os.fork()
                if not forkpid: # pragma: no cover
                    os.setsid() # detach child process from parent
                    self.execve_from(conf, newcmd, env)
                logg.info("%s started PID %s", runs, forkpid)
                run = subprocess_waitpid(forkpid)
                if run.returncode and exe.check:
                    returncode = run.returncode
                    service_result = "failed"
                logg.info("%s stopped PID %s (%s) <-%s>", runs, run.pid,
                          run.returncode or "OK", run.signal or "")
            if pid_file and service_result in ["success"]:
                pid = self.wait_pid_file(pid_file) # application PIDFile
                logg.info("%s start done PID %s [%s]", runs, pid, pid_file)
                if pid:
                    env["MAINPID"] = strE(pid)
            if not pid_file:
                time.sleep(MinimumTimeoutStartSec)
                logg.warning("No PIDFile for forking %s", strQ(conf.filename()))
                status_file = self.get_status_file_from(conf)
                self.set_status_from(conf, "ExecMainCode", strE(returncode))
                active = returncode and "failed" or "active"
                self.write_status_from(conf, AS=active)
        else:
            logg.error("unsupported run type '%s'", runs)
            return False
        # POST sequence
        if not self.is_active_from(conf):
            logg.warning("%s start not active", runs)
            # according to the systemd documentation, a failed start-sequence
            # should execute the ExecStopPost sequence allowing some cleanup.
            env["SERVICE_RESULT"] = service_result
            for cmd in conf.getlist(Service, "ExecStopPost", []):
                exe, newcmd = self.unitfiles.expand_cmd(cmd, env, conf)
                logg.info("post-fail %s", shell_cmd(newcmd))
                forkpid = os.fork()
                if not forkpid:
                    self.execve_from(conf, newcmd, env) # pragma: no cover
                run = subprocess_waitpid(forkpid)
                logg.debug("post-fail done (%s) <-%s>",
                           run.returncode or "OK", run.signal or "")
            if self._only_what[0] not in ["none", "keep"]:
                self.remove_service_directories(conf)
            return False
        else:
            for cmd in conf.getlist(Service, "ExecStartPost", []):
                exe, newcmd = self.unitfiles.expand_cmd(cmd, env, conf)
                logg.info("post-start %s", shell_cmd(newcmd))
                forkpid = os.fork()
                if not forkpid:
                    self.execve_from(conf, newcmd, env) # pragma: no cover
                run = subprocess_waitpid(forkpid)
                logg.debug("post-start done (%s) <-%s>",
                           run.returncode or "OK", run.signal or "")
            return True
    def listen_modules(self, *modules: str) -> bool:
        """ listen [UNIT]... -- listen socket units"""
        missing: List[str] = []
        units: List[str] = []
        for module in modules:
            matched = self.unitfiles.match_units(to_list(module))
            if not matched:
                missing.append(unit_of(module))
                continue
            for unit in matched:
                if unit not in units:
                    units += [unit]
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            self.error |= NOT_FOUND
        return self.listen_units(units) and not missing
    def listen_units(self, units: List[str]) -> bool:
        """ fails if any socket does not start """
        self.wait_system()
        done = True
        started_units = []
        active_units = []
        for unit in self.unitfiles.sorted_after(units):
            started_units.append(unit)
            if not self.listen_unit(unit):
                done = False
            else:
                active_units.append(unit)
        if active_units:
            logg.info("init-loop start")
            sig = self.init_loop_until_stop(started_units)
            logg.info("init-loop %s", sig)
        for unit in reversed(started_units):
            pass # self.stop_unit(unit)
        return done
    def listen_unit(self, unit: str) -> bool:
        conf = self.unitfiles.load_conf(unit)
        if conf is None:
            logg.debug("unit could not be loaded (%s)", unit)
            logg.error("Unit %s not found.", unit)
            return False
        if self.unitfiles.not_user_conf(conf):
            logg.error("Unit %s not for --user mode", unit)
            return False
        return self.listen_unit_from(conf)
    def listen_unit_from(self, conf: SystemctlConf) -> bool:
        if not conf:
            return False
        with waitlock(conf):
            logg.debug(" listen unit %s => %s", conf.name(), strQ(conf.filename()))
            return self.do_listen_unit_from(conf)
    def do_listen_unit_from(self, conf: SystemctlConf) -> bool:
        if conf.name().endswith(".socket"):
            return self.do_start_socket_from(conf)
        else:
            logg.error("listen not implemented for unit type: %s", conf.name())
            return False
    def do_accept_socket_from(self, conf: SystemctlConf, sock: socket.socket) -> bool:
        logg.debug("%s: accepting %s", conf.name(), sock.fileno())
        service_unit = self.get_socket_service_from(conf)
        service_conf = self.unitfiles.load_conf(service_unit)
        if service_conf is None or TestAccept:  # pragma: no cover
            if sock.type == socket.SOCK_STREAM:
                conn, addr = sock.accept()
                data = conn.recv(1024)
                logg.debug("%s: '%s'", conf.name(), data)
                conn.send(b"ERROR: "+data.upper())
                conn.close()
                return False
            if sock.type == socket.SOCK_DGRAM:
                data, sender = sock.recvfrom(1024)
                logg.debug("%s: '%s'", conf.name(), data)
                sock.sendto(b"ERROR: "+data.upper(), sender)
                return False
            logg.error("can not accept socket type %s", strINET(sock.type))
            return False
        return self.do_start_service_from(service_conf)
    def get_socket_service_from(self, conf: SystemctlConf) -> str:
        socket_unit = conf.name()
        accept = conf.getbool(Socket, "Accept", "no")
        service_type = accept and "@.service" or ".service"
        service_name = path_replace_extension(socket_unit, ".socket", service_type)
        service_unit = conf.get(Socket, Service, service_name)
        logg.debug("socket %s -> service %s", socket_unit, service_unit)
        return service_unit
    def do_start_socket_from(self, conf: SystemctlConf) -> bool:
        runs = "socket"
        timeout = self.unitfiles.get_SocketTimeoutSec(conf)
        accept = conf.getbool(Socket, "Accept", "no")
        stream = conf.get(Socket, "ListenStream", "")
        service_unit = self.get_socket_service_from(conf)
        service_conf = self.unitfiles.load_conf(service_unit)
        if service_conf is None:
            logg.debug("unit could not be loaded (%s)", service_unit)
            logg.error("Unit %s not found.", service_unit)
            return False
        env = self.unitfiles.get_env(conf)
        if not self._quiet:
            okee = self.unitfiles.exec_check(conf, env, Socket, "Exec") # all...
            if not okee and _no_reload:
                return False
        if TRUE:
            for cmd in conf.getlist(Socket, "ExecStartPre", []):
                exe, newcmd = self.unitfiles.expand_cmd(cmd, env, conf)
                logg.info("%s pre-start %s", runs, shell_cmd(newcmd))
                forkpid = os.fork()
                if not forkpid:
                    self.execve_from(conf, newcmd, env) # pragma: no cover
                run = subprocess_waitpid(forkpid)
                logg.debug("%s pre-start done (%s) <-%s>", runs,
                           run.returncode or "OK", run.signal or "")
                if run.returncode and exe.check:
                    logg.error("the ExecStartPre control process exited with error code")
                    active = "failed"
                    self.write_status_from(conf, AS=active)
                    return False
        # service_directories = self.create_service_directories(conf)
        # env.update(service_directories)
        listening=False
        if not accept:
            sock = self.create_socket(conf)
            if sock and TestListen:
                listening=True
                self._sockets[conf.name()] = SystemctlSocket(conf, sock)
                service_result = "success"
                state = sock and "active" or "failed"
                self.write_status_from(conf, AS=state)
        if not listening:
            # we do not listen but have the service started right away
            done = self.do_start_service_from(service_conf)
            service_result = done and "success" or "failed"
            if not self.is_active_from(service_conf):
                service_result = "failed"
            state = service_result
            if service_result in ["success"]:
                state = "active"
            self.write_status_from(conf, AS=state)
        # POST sequence
        if service_result in ["failed"]:
            # according to the systemd documentation, a failed start-sequence
            # should execute the ExecStopPost sequence allowing some cleanup.
            env["SERVICE_RESULT"] = service_result
            for cmd in conf.getlist(Socket, "ExecStopPost", []):
                exe, newcmd = self.unitfiles.expand_cmd(cmd, env, conf)
                logg.info("%s post-fail %s", runs, shell_cmd(newcmd))
                forkpid = os.fork()
                if not forkpid:
                    self.execve_from(conf, newcmd, env) # pragma: no cover
                run = subprocess_waitpid(forkpid)
                logg.debug("%s post-fail done (%s) <-%s>", runs,
                           run.returncode or "OK", run.signal or "")
            return False
        else:
            for cmd in conf.getlist(Socket, "ExecStartPost", []):
                exe, newcmd = self.unitfiles.expand_cmd(cmd, env, conf)
                logg.info("%s post-start %s", runs, shell_cmd(newcmd))
                forkpid = os.fork()
                if not forkpid:
                    self.execve_from(conf, newcmd, env) # pragma: no cover
                run = subprocess_waitpid(forkpid)
                logg.debug("%s post-start done (%s) <-%s>", runs,
                           run.returncode or "OK", run.signal or "")
            return True
    def socketlist(self) -> List[SystemctlSocket]:
        return list(self._sockets.values())
    def create_socket(self, conf: SystemctlConf) -> Optional[socket.socket]:
        unsupported = ["ListenUSBFunction", "ListenMessageQueue", "ListenNetlink"]
        unsupported += ["ListenSpecial", "ListenFIFO", "ListenSequentialPacket"]
        for item in unsupported:
            if conf.get(Socket, item, ""):
                logg.warning("%s: %s sockets are not implemented", conf.name(), item)
                self.error |= NOT_OK
                return None
        vListenDatagram = conf.get(Socket, "ListenDatagram", "")
        vListenStream = conf.get(Socket, "ListenStream", "")
        address = vListenStream or vListenDatagram
        m = re.match(r"(/.*)", address)
        if m:
            path = m.group(1)
            sock = self.create_unix_socket(conf, path, not vListenStream)
            self.set_status_from(conf, "path", path)
            return sock
        m = re.match(r"(\d+[.]\d*[.]\d*[.]\d+):(\d+)", address)
        if m:
            addr, port = m.group(1), m.group(2)
            sock = self.create_port_ipv4_socket(conf, addr, port, not vListenStream)
            self.set_status_from(conf, "port", port)
            self.set_status_from(conf, "addr", addr)
            return sock
        m = re.match(r"\[([0-9a-fA-F:]*)\]:(\d+)", address)
        if m:
            addr, port = m.group(1), m.group(2)
            sock = self.create_port_ipv6_socket(conf, addr, port, not vListenStream)
            self.set_status_from(conf, "port", port)
            self.set_status_from(conf, "addr", addr)
            return sock
        m = re.match(r"(\d+)$", address)
        if m:
            port = m.group(1)
            sock = self.create_port_socket(conf, port, not vListenStream)
            self.set_status_from(conf, "port", port)
            return sock
        if re.match("@.*", address):
            logg.warning("%s: abstract namespace socket not implemented (%s)", conf.name(), address)
            return None
        if re.match("vsock:.*", address):
            logg.warning("%s: virtual machine socket not implemented (%s)", conf.name(), address)
            return None
        logg.error("%s: unknown socket address type (%s)", conf.name(), address)
        return None
    def create_unix_socket(self, conf: SystemctlConf, path: str, dgram: bool) -> Optional[socket.socket]:
        sock_stream = dgram and socket.SOCK_DGRAM or socket.SOCK_STREAM
        sock = socket.socket(socket.AF_UNIX, sock_stream)
        try:
            dirmode = conf.get(Socket, "DirectoryMode", "0755")
            mode = conf.get(Socket, "SocketMode", "0666")
            user = conf.get(Socket, "SocketUser", "")
            group = conf.get(Socket, "SocketGroup", "")
            symlinks = conf.getlist(Socket, "SymLinks", [])
            dirpath = os.path.dirname(path)
            if not os.path.isdir(dirpath):
                os.makedirs(dirpath, int(dirmode, 8))
            if os.path.exists(path):
                os.unlink(path)
            sock.bind(path)
            os.fchmod(sock.fileno(), int(mode, 8))
            shutil_fchown(sock.fileno(), user, group)
            if symlinks:
                logg.warning("%s: symlinks for socket not implemented (%s)", conf.name(), path)
        except OSError as e:
            logg.error("%s: create socket failed [%s] >> %s", conf.name(), path, e)
            sock.close()
            return None
        return sock
    def create_port_socket(self, conf: SystemctlConf, port: str, dgram: bool) -> Optional[socket.socket]:
        inet = dgram and socket.SOCK_DGRAM or socket.SOCK_STREAM
        sock = socket.socket(socket.AF_INET, inet)
        try:
            sock.bind(('', int(port)))
            logg.info("%s: bound socket at %s %s:%s", conf.name(), strINET(inet), ALL, port)
        except OSError as e:
            logg.error("%s: create socket failed (%s:%s) >> %s", conf.name(), ALL, port, e)
            sock.close()
            return None
        return sock
    def create_port_ipv4_socket(self, conf: SystemctlConf, addr: str, port: str, dgram: bool) -> Optional[socket.socket]:
        inet = dgram and socket.SOCK_DGRAM or socket.SOCK_STREAM
        sock = socket.socket(socket.AF_INET, inet)
        try:
            sock.bind((addr, int(port)))
            logg.info("%s: bound socket at %s %s:%s", conf.name(), strINET(inet), addr, port)
        except OSError as e:
            logg.error("%s: create socket failed (%s:%s) >> %s", conf.name(), addr, port, e)
            sock.close()
            return None
        return sock
    def create_port_ipv6_socket(self, conf: SystemctlConf, addr: str, port: str, dgram: bool) -> Optional[socket.socket]:
        inet = dgram and socket.SOCK_DGRAM or socket.SOCK_STREAM
        sock = socket.socket(socket.AF_INET6, inet)
        try:
            sock.bind((addr, int(port)))
            logg.info("%s: bound socket at %s [%s]:%s", conf.name(), strINET(inet), addr, port)
        except OSError as e:
            logg.error("%s: create socket failed ([%s]:%s) >> %s", conf.name(), addr, port, e)
            sock.close()
            return None
        return sock
    def extend_exec_env(self, env: Dict[str, str]) -> Dict[str, str]:
        env = env.copy()
        # implant DefaultPath into $PATH
        path = env.get("PATH", DefaultPath)
        parts = path.split(os.pathsep)
        for part in DefaultPath.split(os.pathsep):
            if part and part not in parts:
                parts.append(part)
        env["PATH"] = str(os.pathsep).join(parts)
        # reset locale to system default
        for name in ResetLocale:
            if name in env:
                del env[name]
        locale = {}
        localepath = env.get("LOCALE_CONF", LocaleConf)
        localeparts = localepath.split(os.pathsep)
        for filename in localeparts:
            if os.path.isfile(filename):
                for var, val in read_env_file(filename, self._root):
                    locale[var] = val
                    env[var] = val
        if "LANG" not in locale:
            env["LANG"] = locale.get("LANGUAGE", locale.get("LC_CTYPE", "C"))
        return env
    def dup2_journal_log(self, conf: SystemctlConf) -> None:
        std = self.journal.open_standard_log(conf)
        if EXEC_DUP2:
            os.dup2(std.inp.fileno(), sys.stdin.fileno())
            os.dup2(std.out.fileno(), sys.stdout.fileno())
            os.dup2(std.err.fileno(), sys.stderr.fileno())
        # implicit: std.inp.close(), std.out.close(), std.err.close()
    def execve_from(self, conf: SystemctlConf, cmd: List[str], env: Dict[str, str]) -> NoReturn:
        """ this code is commonly run in a child process // returns exit-code"""
        runs = conf.get(Service, "Type", "simple").lower()
        # logg.debug("%s process for %s => %s", runs, strE(conf.name()), strQ(conf.filename()))
        self.dup2_journal_log(conf)
        cmd_args: List[Union[str, bytes]] = []
        #
        runuser = self.unitfiles.get_User(conf)
        rungroup = self.unitfiles.get_Group(conf)
        xgroups = self.unitfiles.get_SupplementaryGroups(conf)
        envs = shutil_setuid(runuser, rungroup, xgroups)
        badpath = self.chdir_workingdir(conf) # some dirs need setuid before
        if badpath:
            logg.error("(%s): bad workingdir: '%s'", shell_cmd(cmd), badpath)
            sys.exit(1)
        env = self.extend_exec_env(env)
        env.update(envs) # set $HOME to ~$USER
        try:
            if EXEC_SPAWN:
                cmd_args = [arg for arg in cmd] # satisfy mypy
                exitcode = os.spawnvpe(os.P_WAIT, cmd[0], cmd_args, env)
                sys.exit(exitcode)
            else: # pragma: no cover
                os.execve(cmd[0], cmd, env)
                sys.exit(11) # pragma: no cover (can not be reached / bug like mypy#8401)
        except (OSError, RuntimeError) as e:
            logg.error("(%s) >> %s", shell_cmd(cmd), e)
            sys.exit(1)
    def test_start_unit(self, unit: str) -> None:
        """ helper function to test the code that is normally forked off """
        conf = self.unitfiles.load_conf(unit)
        if not conf:
            return None
        env = self.unitfiles.get_env(conf)
        for cmd in conf.getlist(Service, "ExecStart", []):
            exe, newcmd = self.unitfiles.expand_cmd(cmd, env, conf)
            self.execve_from(conf, newcmd, env)
        return None
    def stop_modules(self, *modules: str) -> bool:
        """ stop [UNIT]... -- stop these units """
        missing: List[str] = []
        units: List[str] = []
        for module in modules:
            matched = self.unitfiles.match_units(to_list(module))
            if not matched:
                missing.append(unit_of(module))
                continue
            for unit in matched:
                if unit not in units:
                    units += [unit]
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            self.error |= NOT_FOUND
        return self.stop_units(units) and not missing
    def stop_units(self, units: List[str]) -> bool:
        """ fails if any unit fails to stop """
        self.wait_system()
        done = True
        for unit in reversed(self.unitfiles.sorted_after(units)):
            if not self.stop_unit(unit):
                done = False
        return done
    def stop_unit(self, unit: str) -> bool:
        conf = self.unitfiles.load_conf(unit)
        if conf is None:
            logg.error("Unit %s not found.", unit)
            return False
        if self.unitfiles.not_user_conf(conf):
            logg.error("Unit %s not for --user mode", unit)
            return False
        return self.stop_unit_from(conf)

    def stop_unit_from(self, conf: SystemctlConf) -> bool:
        if not conf:
            return False
        if self.unitfiles.syntax_check(conf) > 100:
            return False
        with waitlock(conf):
            logg.info(" stop unit %s => %s", conf.name(), strQ(conf.filename()))
            return self.do_stop_unit_from(conf)
    def do_stop_unit_from(self, conf: SystemctlConf) -> bool:
        if conf.name().endswith(".service"):
            return self.do_stop_service_from(conf)
        elif conf.name().endswith(".socket"):
            return self.do_stop_socket_from(conf)
        elif conf.name().endswith(".target"):
            return self.do_stop_target_from(conf)
        else:
            logg.error("stop not implemented for unit type: %s", conf.name())
            return False
    def do_stop_service_from(self, conf: SystemctlConf) -> bool:
        pid: Optional[int]
        timeout = self.unitfiles.get_TimeoutStopSec(conf)
        runs = conf.get(Service, "Type", "simple").lower()
        env = self.unitfiles.get_env(conf)
        if not self._quiet:
            okee = self.unitfiles.exec_check(conf, env, Service, "ExecStop")
            if not okee and _no_reload:
                return False
        service_directories = self.env_service_directories(conf)
        env.update(service_directories)
        returncode = 0
        service_result = "success"
        if runs in ["oneshot"]:
            status_file = self.get_status_file_from(conf)
            if self.get_status_from(conf, "ActiveState", "unknown") == "inactive":
                logg.warning("the service is already down once")
                return True
            for cmd in conf.getlist(Service, "ExecStop", []):
                exe, newcmd = self.unitfiles.expand_cmd(cmd, env, conf)
                logg.info("%s stop %s", runs, shell_cmd(newcmd))
                forkpid = os.fork()
                if not forkpid:
                    self.execve_from(conf, newcmd, env) # pragma: no cover
                run = subprocess_waitpid(forkpid)
                if run.returncode and exe.check:
                    returncode = run.returncode
                    service_result = "failed"
                    break
            if TRUE:
                if returncode:
                    self.set_status_from(conf, "ExecStopCode", strE(returncode))
                    self.write_status_from(conf, AS="failed")
                else:
                    self.clean_status_from(conf) # "inactive"
        # fallback Stop => Kill for ["simple","notify","forking"]
        elif not conf.getlist(Service, "ExecStop", []):
            logg.info("no ExecStop => systemctl kill")
            if TRUE:
                self.do_kill_unit_from(conf)
                self.clean_pid_file_from(conf)
                self.clean_status_from(conf) # "inactive"
        elif runs in ["simple", "exec", "notify", "idle"]:
            status_file = self.get_status_file_from(conf)
            size = os.path.exists(status_file) and os.path.getsize(status_file)
            logg.info("STATUS %s %s", status_file, size)
            pid = 0
            for cmd in conf.getlist(Service, "ExecStop", []):
                env["MAINPID"] = strE(self.read_mainpid_from(conf))
                exe, newcmd = self.unitfiles.expand_cmd(cmd, env, conf)
                logg.info("%s stop %s", runs, shell_cmd(newcmd))
                forkpid = os.fork()
                if not forkpid:
                    self.execve_from(conf, newcmd, env) # pragma: no cover
                run = subprocess_waitpid(forkpid)
                run = must_have_failed(run, newcmd) # TODO: a workaround
                # self.write_status_from(conf, MainPID=run.pid) # no ExecStop
                if run.returncode and exe.check:
                    returncode = run.returncode
                    service_result = "failed"
                    break
            pid = to_intN(env.get("MAINPID"))
            if pid:
                if self.wait_vanished_pid(pid, timeout):
                    self.clean_pid_file_from(conf)
                    self.clean_status_from(conf) # "inactive"
            else:
                logg.info("%s sleep as no PID was found on Stop", runs)
                time.sleep(MinimumTimeoutStopSec)
                pid = self.read_mainpid_from(conf)
                if not pid or not pid_exists(pid) or pid_zombie(pid):
                    self.clean_pid_file_from(conf)
                self.clean_status_from(conf) # "inactive"
        elif runs in ["forking"]:
            status_file = self.get_status_file_from(conf)
            pid_file = self.pid_file_from(conf)
            for cmd in conf.getlist(Service, "ExecStop", []):
                # active = self.is_active_from(conf)
                if pid_file:
                    new_pid = self.read_mainpid_from(conf)
                    if new_pid:
                        env["MAINPID"] = strE(new_pid)
                exe, newcmd = self.unitfiles.expand_cmd(cmd, env, conf)
                logg.info("fork stop %s", shell_cmd(newcmd))
                forkpid = os.fork()
                if not forkpid:
                    self.execve_from(conf, newcmd, env) # pragma: no cover
                run = subprocess_waitpid(forkpid)
                if run.returncode and exe.check:
                    returncode = run.returncode
                    service_result = "failed"
                    break
            pid = to_intN(env.get("MAINPID"))
            if pid:
                if self.wait_vanished_pid(pid, timeout):
                    self.clean_pid_file_from(conf)
            else:
                logg.info("%s sleep as no PID was found on Stop", runs)
                time.sleep(MinimumTimeoutStopSec)
                pid = self.read_mainpid_from(conf)
                if not pid or not pid_exists(pid) or pid_zombie(pid):
                    self.clean_pid_file_from(conf)
            if returncode:
                if os.path.isfile(status_file):
                    self.set_status_from(conf, "ExecStopCode", strE(returncode))
                    self.write_status_from(conf, AS="failed")
            else:
                self.clean_status_from(conf) # "inactive"
        else:
            logg.error("unsupported run type '%s'", runs)
            return False
        # POST sequence
        if not self.is_active_from(conf):
            env["SERVICE_RESULT"] = service_result
            for cmd in conf.getlist(Service, "ExecStopPost", []):
                exe, newcmd = self.unitfiles.expand_cmd(cmd, env, conf)
                logg.info("post-stop %s", shell_cmd(newcmd))
                forkpid = os.fork()
                if not forkpid:
                    self.execve_from(conf, newcmd, env) # pragma: no cover
                run = subprocess_waitpid(forkpid)
                logg.debug("post-stop done (%s) <-%s>",
                           run.returncode or "OK", run.signal or "")
        if self._only_what[0] not in ["none", "keep"]:
            self.remove_service_directories(conf)
        return service_result == "success"
    def do_stop_socket_from(self, conf: SystemctlConf) -> bool:
        runs = "socket"
        timeout = self.unitfiles.get_SocketTimeoutSec(conf)
        accept = conf.getbool(Socket, "Accept", "no")
        service_unit = self.get_socket_service_from(conf)
        service_conf = self.unitfiles.load_conf(service_unit)
        if service_conf is None:
            logg.debug("unit could not be loaded (%s)", service_unit)
            logg.error("Unit %s not found.", service_unit)
            return False
        env = self.unitfiles.get_env(conf)
        if not self._quiet:
            okee = self.unitfiles.exec_check(conf, env, Socket, "ExecStop")
            if not okee and _no_reload:
                return False
        if not accept:
            # we do not listen but have the service started right away
            done = self.do_stop_service_from(service_conf)
            service_result = done and "success" or "failed"
        else:
            done = self.do_stop_service_from(service_conf)
            service_result = done and "success" or "failed"
        # service_directories = self.env_service_directories(conf)
        # env.update(service_directories)
        # POST sequence
        if not self.is_active_from(conf):
            env["SERVICE_RESULT"] = service_result
            for cmd in conf.getlist(Socket, "ExecStopPost", []):
                exe, newcmd = self.unitfiles.expand_cmd(cmd, env, conf)
                logg.info("post-stop %s", shell_cmd(newcmd))
                forkpid = os.fork()
                if not forkpid:
                    self.execve_from(conf, newcmd, env) # pragma: no cover
                run = subprocess_waitpid(forkpid)
                logg.debug("post-stop done (%s) <-%s>",
                           run.returncode or "OK", run.signal or "")
        return service_result == "success"
    def wait_vanished_pid(self, pid: int, timeout: float) -> bool:
        if not pid:
            return True
        if not self.is_active_pid(pid):
            return True
        for attempt in range(int(timeout)):
            time.sleep(1) # until TimeoutStopSec
            logg.debug("%s wait for PID %s to vanish (%ss)", delayed(attempt), pid, timeout)
            if not self.is_active_pid(pid):
                logg.info(" %s wait for PID %s is done", delayed(attempt), pid)
                return True
        logg.info("%s wait for PID %s failed", delayed(int(timeout)), pid)
        return False
    def reload_modules(self, *modules: str) -> bool:
        """ reload [UNIT]... -- reload these units """
        self.wait_system()
        missing: List[str] = []
        units: List[str] = []
        for module in modules:
            matched = self.unitfiles.match_units(to_list(module))
            if not matched:
                missing.append(unit_of(module))
                continue
            for unit in matched:
                if unit not in units:
                    units += [unit]
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            self.error |= NOT_FOUND
        return self.reload_units(units) and not missing
    def reload_units(self, units: List[str]) -> bool:
        """ fails if any unit fails to reload """
        self.wait_system()
        done = True
        for unit in self.unitfiles.sorted_after(units):
            if not self.reload_unit(unit):
                done = False
        return done
    def reload_unit(self, unit: str) -> bool:
        conf = self.unitfiles.load_conf(unit)
        if conf is None:
            logg.error("Unit %s not found.", unit)
            return False
        if self.unitfiles.not_user_conf(conf):
            logg.error("Unit %s not for --user mode", unit)
            return False
        return self.reload_unit_from(conf)
    def reload_unit_from(self, conf: SystemctlConf) -> bool:
        if not conf:
            return False
        if self.unitfiles.syntax_check(conf) > 100:
            return False
        with waitlock(conf):
            logg.info(" reload unit %s => %s", conf.name(), strQ(conf.filename()))
            return self.do_reload_unit_from(conf)
    def do_reload_unit_from(self, conf: SystemctlConf) -> bool:
        if conf.name().endswith(".service"):
            return self.do_reload_service_from(conf)
        elif conf.name().endswith(".socket"):
            service_unit = self.get_socket_service_from(conf)
            service_conf = self.unitfiles.load_conf(service_unit)
            if service_conf:
                return self.do_reload_service_from(service_conf)
            else:
                logg.error("no %s found for unit type: %s", service_unit, conf.name())
                return False
        elif conf.name().endswith(".target"):
            return self.do_reload_target_from(conf)
        else:
            logg.error("reload not implemented for unit type: %s", conf.name())
            return False
    def do_reload_service_from(self, conf: SystemctlConf) -> bool:
        runs = conf.get(Service, "Type", "simple").lower()
        env = self.unitfiles.get_env(conf)
        if not self._quiet:
            okee = self.unitfiles.exec_check(conf, env, Service, "ExecReload")
            if not okee and _no_reload:
                return False
        initscript = conf.filename()
        if self.unitfiles.is_sysv_file(initscript):
            status_file = self.get_status_file_from(conf)
            if initscript:
                newcmd = [initscript, "reload"]
                env["SYSTEMCTL_SKIP_REDIRECT"] = "yes"
                logg.info("%s reload %s", runs, shell_cmd(newcmd))
                forkpid = os.fork()
                if not forkpid:
                    self.execve_from(conf, newcmd, env) # pragma: nocover
                run = subprocess_waitpid(forkpid)
                self.set_status_from(conf, "ExecReloadCode", strE(run.returncode))
                if run.returncode:
                    self.write_status_from(conf, AS="failed")
                    return False
                else:
                    self.write_status_from(conf, AS="active")
                    return True
        service_directories = self.env_service_directories(conf)
        env.update(service_directories)
        if runs in ["simple", "exec", "notify", "forking", "idle"]:
            if not self.is_active_from(conf):
                logg.info("no reload on inactive service %s", conf.name())
                return True
            for cmd in conf.getlist(Service, "ExecReload", []):
                env["MAINPID"] = strE(self.read_mainpid_from(conf))
                exe, newcmd = self.unitfiles.expand_cmd(cmd, env, conf)
                logg.info("%s reload %s", runs, shell_cmd(newcmd))
                forkpid = os.fork()
                if not forkpid:
                    self.execve_from(conf, newcmd, env) # pragma: no cover
                run = subprocess_waitpid(forkpid)
                if run.returncode and exe.check:
                    logg.error("Job for %s failed because the control process exited with error code. (%s)",
                               conf.name(), run.returncode)
                    return False
            time.sleep(MinimumYield)
            return True
        elif runs in ["oneshot"]:
            logg.debug("ignored run type '%s' for reload", runs)
            return True
        else:
            logg.error("unsupported run type '%s'", runs)
            return False
    def restart_modules(self, *modules: str) -> bool:
        """ restart [UNIT]... -- restart these units """
        missing: List[str] = []
        units: List[str] = []
        for module in modules:
            matched = self.unitfiles.match_units(to_list(module))
            if not matched:
                missing.append(unit_of(module))
                continue
            for unit in matched:
                if unit not in units:
                    units += [unit]
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            self.error |= NOT_FOUND
        return self.restart_units(units) and not missing
    def restart_units(self, units: List[str]) -> bool:
        """ fails if any unit fails to restart """
        self.wait_system()
        done = True
        for unit in self.unitfiles.sorted_after(units):
            if not self.restart_unit(unit):
                done = False
        return done
    def restart_unit(self, unit: str) -> bool:
        conf = self.unitfiles.load_conf(unit)
        if conf is None:
            logg.error("Unit %s not found.", unit)
            return False
        if self.unitfiles.not_user_conf(conf):
            logg.error("Unit %s not for --user mode", unit)
            return False
        return self.restart_unit_from(conf)
    def restart_unit_from(self, conf: SystemctlConf) -> bool:
        if not conf:
            return False
        if self.unitfiles.syntax_check(conf) > 100:
            return False
        with waitlock(conf):
            if conf.name().endswith(".service"):
                logg.info(" restart service %s => %s", conf.name(), strQ(conf.filename()))
                if not self.is_active_from(conf):
                    return self.do_start_unit_from(conf)
                else:
                    return self.do_restart_unit_from(conf)
            else:
                return self.do_restart_unit_from(conf)
    def do_restart_unit_from(self, conf: SystemctlConf) -> bool:
        logg.info("(restart) => stop/start %s", conf.name())
        self.do_stop_unit_from(conf)
        return self.do_start_unit_from(conf)
    def try_restart_modules(self, *modules: str) -> bool:
        """ try-restart [UNIT]... -- try-restart these units """
        missing: List[str] = []
        units: List[str] = []
        for module in modules:
            matched = self.unitfiles.match_units(to_list(module))
            if not matched:
                missing.append(unit_of(module))
                continue
            for unit in matched:
                if unit not in units:
                    units += [unit]
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            self.error |= NOT_FOUND
        return self.try_restart_units(units) and not missing
    def try_restart_units(self, units: List[str]) -> bool:
        """ fails if any module fails to try-restart """
        self.wait_system()
        done = True
        for unit in self.unitfiles.sorted_after(units):
            if not self.try_restart_unit(unit):
                done = False
        return done
    def try_restart_unit(self, unit: str) -> bool:
        """ only do 'restart' if 'active' """
        conf = self.unitfiles.load_conf(unit)
        if conf is None:
            logg.error("Unit %s not found.", unit)
            return False
        if self.unitfiles.not_user_conf(conf):
            logg.error("Unit %s not for --user mode", unit)
            return False
        with waitlock(conf):
            logg.info(" try-restart unit %s => %s", conf.name(), strQ(conf.filename()))
            if self.is_active_from(conf):
                return self.do_restart_unit_from(conf)
        return True
    def reload_or_restart_modules(self, *modules: str) -> bool:
        """ reload-or-restart [UNIT]... -- reload or restart these units """
        missing: List[str] = []
        units: List[str] = []
        for module in modules:
            matched = self.unitfiles.match_units(to_list(module))
            if not matched:
                missing.append(unit_of(module))
                continue
            for unit in matched:
                if unit not in units:
                    units += [unit]
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            self.error |= NOT_FOUND
        return self.reload_or_restart_units(units) and not missing
    def reload_or_restart_units(self, units: List[str]) -> bool:
        """ fails if any unit does not reload-or-restart """
        self.wait_system()
        done = True
        for unit in self.unitfiles.sorted_after(units):
            if not self.reload_or_restart_unit(unit):
                done = False
        return done
    def reload_or_restart_unit(self, unit: str) -> bool:
        """ do 'reload' if specified, otherwise do 'restart' """
        conf = self.unitfiles.load_conf(unit)
        if conf is None:
            logg.error("Unit %s not found.", unit)
            return False
        if self.unitfiles.not_user_conf(conf):
            logg.error("Unit %s not for --user mode", unit)
            return False
        return self.reload_or_restart_unit_from(conf)
    def reload_or_restart_unit_from(self, conf: SystemctlConf) -> bool:
        """ do 'reload' if specified, otherwise do 'restart' """
        if not conf:
            return False
        with waitlock(conf):
            logg.info(" reload-or-restart unit %s => %s", conf.name(), strQ(conf.filename()))
            return self.do_reload_or_restart_unit_from(conf)
    def do_reload_or_restart_unit_from(self, conf: SystemctlConf) -> bool:
        if not self.is_active_from(conf):
            # try: self.stop_unit_from(conf)
            # except Exception as e: pass
            return self.do_start_unit_from(conf)
        elif conf.getlist(Service, "ExecReload", []):
            logg.info("found service to have ExecReload -> 'reload'")
            return self.do_reload_unit_from(conf)
        else:
            logg.info("found service without ExecReload -> 'restart'")
            return self.do_restart_unit_from(conf)
    def reload_or_try_restart_modules(self, *modules: str) -> bool:
        """ reload-or-try-restart [UNIT]... -- reload or try-restart these units """
        missing: List[str] = []
        units: List[str] = []
        for module in modules:
            matched = self.unitfiles.match_units(to_list(module))
            if not matched:
                missing.append(unit_of(module))
                continue
            for unit in matched:
                if unit not in units:
                    units += [unit]
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            self.error |= NOT_FOUND
        return self.reload_or_try_restart_units(units) and not missing
    def reload_or_try_restart_units(self, units: List[str]) -> bool:
        """ fails if any unit fails to reload-or-try-restart """
        self.wait_system()
        done = True
        for unit in self.unitfiles.sorted_after(units):
            if not self.reload_or_try_restart_unit(unit):
                done = False
        return done
    def reload_or_try_restart_unit(self, unit: str) -> bool:
        conf = self.unitfiles.load_conf(unit)
        if conf is None:
            logg.error("Unit %s not found.", unit)
            return False
        if self.unitfiles.not_user_conf(conf):
            logg.error("Unit %s not for --user mode", unit)
            return False
        return self.reload_or_try_restart_unit_from(conf)
    def reload_or_try_restart_unit_from(self, conf: SystemctlConf) -> bool:
        with waitlock(conf):
            logg.info(" reload-or-try-restart unit %s => %s", conf.name(), strQ(conf.filename()))
            return self.do_reload_or_try_restart_unit_from(conf)
    def do_reload_or_try_restart_unit_from(self, conf: SystemctlConf) -> bool:
        if conf.getlist(Service, "ExecReload", []):
            return self.do_reload_unit_from(conf)
        elif not self.is_active_from(conf):
            return True
        else:
            return self.do_restart_unit_from(conf)
    def kill_modules(self, *modules: str) -> bool:
        """ kill [UNIT]... -- kill these units """
        missing: List[str] = []
        units: List[str] = []
        for module in modules:
            matched = self.unitfiles.match_units(to_list(module))
            if not matched:
                missing.append(unit_of(module))
                continue
            for unit in matched:
                if unit not in units:
                    units += [unit]
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            # self.error |= NOT_FOUND
        return self.kill_units(units) and not missing
    def kill_units(self, units: List[str]) -> bool:
        """ fails if any unit could not be killed """
        self.wait_system()
        done = True
        for unit in reversed(self.unitfiles.sorted_after(units)):
            if not self.kill_unit(unit):
                done = False
        return done
    def kill_unit(self, unit: str) -> bool:
        conf = self.unitfiles.load_conf(unit)
        if conf is None:
            logg.error("Unit %s not found.", unit)
            return False
        if self.unitfiles.not_user_conf(conf):
            logg.error("Unit %s not for --user mode", unit)
            return False
        return self.kill_unit_from(conf)
    def kill_unit_from(self, conf: SystemctlConf) -> bool:
        if not conf:
            return False
        with waitlock(conf):
            logg.info(" kill unit %s => %s", conf.name(), strQ(conf.filename()))
            return self.do_kill_unit_from(conf)
    def do_kill_unit_from(self, conf: SystemctlConf) -> bool:
        started = time.monotonic()
        doSendSIGKILL = self.unitfiles.get_SendSIGKILL(conf)
        doSendSIGHUP = self.unitfiles.get_SendSIGHUP(conf)
        useKillMode = self.unitfiles.get_KillMode(conf)
        useKillSignal = self.unitfiles.get_KillSignal(conf)
        kill_signal = getattr(signal, useKillSignal)
        timeout = self.unitfiles.get_TimeoutStopSec(conf)
        status_file = self.get_status_file_from(conf)
        size = os.path.exists(status_file) and os.path.getsize(status_file)
        logg.info("STATUS %s %s", status_file, size)
        mainpid = self.read_mainpid_from(conf)
        self.clean_status_from(conf) # clear RemainAfterExit and TimeoutStartSec
        if not mainpid:
            if useKillMode in ["control-group"]:
                logg.warning("no main PID %s", strQ(conf.filename()))
                logg.warning("and there is no control-group here")
            else:
                logg.info("no main PID %s", strQ(conf.filename()))
            return False
        if not pid_exists(mainpid) or pid_zombie(mainpid):
            logg.debug("ignoring children when mainpid is already dead")
            # because we list child processes, not processes in control-group
            return True
        pidlist = self.pidlist_of(mainpid) # here
        if pid_exists(mainpid):
            logg.info("stop kill PID %s", mainpid)
            self._kill_pid(mainpid, kill_signal)
        if useKillMode in ["control-group"]:
            if len(pidlist) > 1:
                logg.info("stop control-group PIDs %s", pidlist)
            for pid in pidlist:
                if pid != mainpid:
                    self._kill_pid(pid, kill_signal)
        if doSendSIGHUP:
            logg.info("stop SendSIGHUP to PIDs %s", pidlist)
            for pid in pidlist:
                self._kill_pid(pid, signal.SIGHUP)
        # wait for the processes to have exited
        while True:
            dead = True
            for pid in pidlist:
                if pid_exists(pid) and not pid_zombie(pid):
                    dead = False
                    break
            if dead:
                break
            if time.monotonic() > started + timeout:
                logg.info("service PIDs not stopped after %s", timeout)
                break
            time.sleep(1) # until TimeoutStopSec
        if dead or not doSendSIGKILL:
            logg.info("done kill PID %s %s", mainpid, dead and "OK")
            return dead
        if useKillMode in ["control-group", "mixed"]:
            logg.info("hard kill PIDs %s", pidlist)
            for pid in pidlist:
                if pid != mainpid:
                    self._kill_pid(pid, signal.SIGKILL)
            time.sleep(MinimumYield)
        # useKillMode in [ "control-group", "mixed", "process" ]
        if pid_exists(mainpid):
            logg.info("hard kill PID %s", mainpid)
            self._kill_pid(mainpid, signal.SIGKILL)
            time.sleep(MinimumYield)
        dead = not pid_exists(mainpid) or pid_zombie(mainpid)
        logg.info("done hard kill PID %s %s", mainpid, dead and "OK")
        return dead
    def _kill_pid(self, pid: int, kill_signal: Optional[int] = None) -> bool:
        try:
            sig = kill_signal or signal.SIGTERM
            os.kill(pid, sig)
        except OSError as e:
            if e.errno == errno.ESRCH or e.errno == errno.ENOENT:
                logg.debug("kill PID %s => No such process", pid)
                return True
            else:
                logg.error("kill PID %s => %s", pid, str(e))
                return False
        return not pid_exists(pid) or pid_zombie(pid)
    def is_active_modules(self, *modules: str) -> List[str]:
        """ is-active [UNIT].. -- check if these units are in active state
        implements True if all is-active = True """
        # systemctl returns multiple lines, one for each argument
        #   "active" when is_active
        #   "inactive" when not is_active
        #   "unknown" when not enabled
        # The return code is set to
        #   0 when "active"
        #   1 when unit is not found
        #   3 when any "inactive" or "unknown"
        # However: # TODO! BUG in original systemctl!
        #   documentation says " exit code 0 if at least one is active"
        #   and "Unless --quiet is specified, print the unit state"
        units: List[str]
        units = []
        results: List[str] = []
        for module in modules:
            units = self.unitfiles.match_units(to_list(module))
            if not units:
                logg.error("Unit %s not found.", unit_of(module))
                # self.error |= NOT_FOUND
                self.error |= NOT_ACTIVE
                results += ["inactive"]
                continue
            for unit in units:
                active = self.get_active_unit(unit)
                enabled = self.enabled_unit(unit)
                if enabled != "enabled" and ACTIVE_IF_ENABLED:
                    active = "inactive" # "unknown"
                results += [active]
                break
        # how it should work:
        status = "active" in results
        # how 'systemctl' works:
        non_active = [result for result in results if result != "active"]
        if non_active:
            self.error |= NOT_ACTIVE
        if non_active:
            self.error |= NOT_OK # status
        if _quiet:
            return []
        return results
    def is_active_from(self, conf: SystemctlConf) -> bool:
        """ used in try-restart/other commands to check if needed. """
        if not conf:
            return False
        return self.get_active_from(conf) == "active"
    def active_pid_from(self, conf: SystemctlConf) -> Optional[int]:
        if not conf:
            return False
        pid = self.read_mainpid_from(conf)
        return self.is_active_pid(pid)
    def is_active_pid(self, pid: Optional[int]) -> Optional[int]:
        """ returns pid if the pid is still an active process """
        if pid and pid_exists(pid) and not pid_zombie(pid):
            return pid # usually a string (not null)
        return None
    def get_active_unit(self, unit: str) -> str:
        """ returns 'active' 'inactive' 'failed' 'unknown' """
        conf = self.unitfiles.load_conf(unit)
        if not conf:
            logg.warning("Unit %s not found.", unit)
            return "unknown"
        else:
            return self.get_active_from(conf)
    def get_active_from(self, conf: SystemctlConf) -> str:
        if conf.name().endswith(".service"):
            return self.get_active_service_from(conf)
        elif conf.name().endswith(".socket"):
            service_unit = self.get_socket_service_from(conf)
            service_conf = self.unitfiles.load_conf(service_unit)
            return self.get_active_service_from(service_conf)
        elif conf.name().endswith(".target"):
            return self.get_active_target_from(conf)
        else:
            logg.debug("is-active not implemented for unit type: %s", conf.name())
            return "unknown" # TODO: "inactive" ?
    def get_active_service_from(self, conf: Optional[SystemctlConf]) -> str:
        """ returns 'active' 'inactive' 'failed' 'unknown' """
        # used in try-restart/other commands to check if needed.
        if not conf:
            return "unknown"
        pid_file = self.pid_file_from(conf)
        if pid_file: # application PIDFile
            if not os.path.exists(pid_file):
                return "inactive"
        status_file = self.get_status_file_from(conf)
        if self.getsize(status_file):
            state = self.get_status_from(conf, "ActiveState", "")
            if state:
                logg.log(DEBUG_STATUS, "get_status_from %s => %s", conf.name(), state)
                return state
        pid = self.read_mainpid_from(conf)
        logg.log(DEBUG_STATUS, "pid_file '%s' => PID %s", pid_file or status_file, strE(pid))
        if pid:
            if not pid_exists(pid) or pid_zombie(pid):
                return "failed"
            return "active"
        else:
            return "inactive"
    def get_active_target_from(self, conf: SystemctlConf) -> str:
        """ returns 'active' 'inactive' 'failed' 'unknown' """
        return self.get_active_target(conf.name())
    def get_active_target(self, target: str) -> str:
        """ returns 'active' 'inactive' 'failed' 'unknown' """
        if target in self.get_active_target_list():
            status = self.is_system_running()
            if status in ["running"]:
                return "active"
            return "inactive"
        else:
            services = self.target_default_services(target)
            result = "active"
            for service in services:
                conf = self.unitfiles.load_conf(service)
                if conf:
                    state = self.get_active_from(conf)
                    if state in ["failed"]:
                        result = state
                    elif state not in ["active"]:
                        result = state
            return result
    def get_active_target_list(self) -> List[str]:
        current_target = self.get_default_target()
        target_list = self.unitfiles.get_target_list(current_target)
        target_list += [self.DefaultUnit] # upper end
        target_list += [SysInitTarget] # lower end
        return target_list
    def get_substate_from(self, conf: SystemctlConf) -> Optional[str]:
        """ returns 'running' 'exited' 'dead' 'failed' 'plugged' 'mounted' """
        if not conf:
            return None
        pid_file = self.pid_file_from(conf)
        if pid_file:
            if not os.path.exists(pid_file):
                return "dead"
        status_file = self.get_status_file_from(conf)
        if self.getsize(status_file):
            state = self.get_status_from(conf, "ActiveState", "")
            if state:
                if state in ["active"]:
                    return self.get_status_from(conf, "SubState", "running")
                else:
                    return self.get_status_from(conf, "SubState", "dead")
        pid = self.read_mainpid_from(conf)
        logg.log(DEBUG_STATUS, "pid_file '%s' => PID %s", pid_file or status_file, strE(pid))
        if pid:
            if not pid_exists(pid) or pid_zombie(pid):
                return "failed"
            return "running"
        else:
            return "dead"
    def is_failed_modules(self, *modules: str) -> List[str]:
        """ is-failed [UNIT]... -- check if these units are in failes state
        implements True if any is-active = True """
        units: List[str] = []
        missing: List[str] = []
        results: List[str] = []
        for module in modules:
            units = self.unitfiles.match_units(to_list(module))
            if not units:
                missing.append(unit_of(module))
                results += ["inactive"]
                continue
            for unit in units:
                active = self.get_active_unit(unit)
                enabled = self.enabled_unit(unit)
                if enabled != "enabled" and ACTIVE_IF_ENABLED:
                    active = "inactive"
                results += [active]
                break
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            # self.error |= NOT_FOUND
        if "failed" in results:
            self.error = 0
        else:
            self.error |= NOT_OK
        if _quiet:
            return []
        return results
    def is_failed_from(self, conf: SystemctlConf) -> bool:
        if conf is None:
            return True
        return self.get_active_from(conf) == "failed"
    def reset_failed_modules(self, *modules: str) -> bool:
        """ reset-failed [UNIT]... -- Reset failed state for all, one, or more units """
        missing: List[str] = []
        units: List[str] = []
        status = True
        for module in modules:
            units = self.unitfiles.match_units(to_list(module))
            if not units:
                missing.append(unit_of(module))
                continue
            for unit in units:
                if not self.reset_failed_unit(unit):
                    logg.error("Unit %s could not be reset.", unit_of(module))
                    status = False
                break
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            # self.error |= NOT_FOUND
        return status and not missing
    def reset_failed_unit(self, unit: str) -> bool:
        conf = self.unitfiles.load_conf(unit)
        if not conf:
            logg.warning("Unit %s not found.", unit)
            return False
        if self.unitfiles.not_user_conf(conf):
            logg.error("Unit %s not for --user mode", unit)
            return False
        return self.reset_failed_from(conf)
    def reset_failed_from(self, conf: SystemctlConf) -> bool:
        if conf is None:
            return True
        if not self.is_failed_from(conf):
            return False
        done = False
        status_file = self.get_status_file_from(conf)
        if status_file and os.path.exists(status_file):
            try:
                os.remove(status_file)
                done = True
                logg.debug("done rm %s", status_file)
            except OSError as e:
                logg.error("while rm %s >> %s", status_file, e)
        pid_file = self.pid_file_from(conf)
        if pid_file and os.path.exists(pid_file):
            try:
                os.remove(pid_file)
                done = True
                logg.debug("done rm %s", pid_file)
            except OSError as e:
                logg.error("while rm %s >> %s", pid_file, e)
        return done
    def status_modules(self, *modules: str) -> str:
        """ status [UNIT]... check the status of these units.
        """
        missing: List[str] = []
        units: List[str] = []
        for module in modules:
            matched = self.unitfiles.match_units(to_list(module))
            if not matched:
                missing.append(unit_of(module))
                continue
            for unit in matched:
                if unit not in units:
                    units += [unit]
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            self.error |= NOT_FOUND
            # self.error |= NOT_OK | NOT_ACTIVE # 3
            # # same as (dead) # original behaviour # FIXME
        return self.status_units(units)
    def status_units(self, units: List[str]) -> str:
        """ concatenates the status output of all units
            and the last non-successful statuscode """
        status = 0
        result = ""
        for unit in units:
            status1, result1 = self.status_unit(unit)
            if status1:
                status = status1
            if result:
                result += "\n\n"
            result += result1
        if status:
            self.error |= NOT_OK | NOT_ACTIVE # 3
        return result
    def status_unit(self, unit: str) -> Tuple[int, str]:
        conf = self.unitfiles.get_conf(unit)
        result = "%s - %s" % (unit, self.unitfiles.get_Description(conf))
        loaded = conf.is_loaded()
        if loaded:
            filename = str(conf.filename())
            enabled = self.enabled_from(conf)
            result += F"\n    Loaded: {loaded} ({filename}, {enabled})"
            for path in conf.overrides():
                result += F"\n    Drop-In: {path}"
        else:
            result += "\n    Loaded: failed"
            return 3, result
        active = self.get_active_from(conf)
        substate = self.get_substate_from(conf)
        result += F"\n    Active: {active} ({substate})"
        if active == "active":
            return 0, result
        else:
            return 3, result
    def cat_modules(self, *modules: str) -> str:
        """ cat [UNIT]... show the *.system file for these"
        """
        missing: List[str] = []
        units: List[str] = []
        for module in modules:
            matched = self.unitfiles.match_units(to_list(module))
            if not matched:
                missing.append(unit_of(module))
                continue
            for unit in matched:
                if unit not in units:
                    units += [unit]
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            # self.error |= NOT_FOUND
            self.error |= NOT_OK
        result = self.cat_units(units)
        return result
    def cat_units(self, units: List[str]) -> str:
        done = True
        result = ""
        for unit in units:
            text = self.cat_unit(unit)
            if not text:
                done = False
            else:
                if result:
                    result += "\n\n"
                result += text
        if not done:
            self.error = NOT_OK
        return result
    def cat_unit(self, unit: str) -> Optional[str]:
        try:
            unit_file = self.unitfiles.unit_file(unit)
            if unit_file:
                return open(unit_file).read()
            logg.error("No files found for %s", unit)
        except OSError as e:
            print(F"Unit {unit} is not-loaded >> {e}")
        self.error |= NOT_OK
        return None
    ##
    ##
    def preset_modules(self, *modules: str) -> bool:
        """ preset [UNIT]... -- set 'enabled' when in *.preset
        """
        if self.unitfiles.user_mode():
            logg.warning("preset makes no sense in --user mode")
            return True
        missing: List[str] = []
        units: List[str] = []
        for module in modules:
            matched = self.unitfiles.match_units(to_list(module))
            if not matched:
                missing.append(unit_of(module))
                continue
            for unit in matched:
                if unit not in units:
                    units += [unit]
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            # self.error |= NOT_FOIUND
        return self.preset_units(units) and not missing
    def preset_units(self, units: List[str]) -> bool:
        """ fails if any unit could not be changed """
        self.wait_system()
        fails = 0
        found = 0
        for unit in units:
            status = self.unitfiles.get_preset_of_unit(unit)
            if not status:
                continue
            found += 1
            if status.startswith("enable"):
                if self._preset_mode == "disable":
                    continue
                logg.info("preset enable %s", unit)
                if not self.enable_unit(unit):
                    logg.warning("failed to enable %s", unit)
                    fails += 1
            if status.startswith("disable"):
                if self._preset_mode == "enable":
                    continue
                logg.info("preset disable %s", unit)
                if not self.disable_unit(unit):
                    logg.warning("failed to disable %s", unit)
                    fails += 1
        return not fails and not not found
    def preset_all_modules(self, *modules: str) -> bool:
        """ preset-all -- run 'preset' on all services
        enable or disable services according to *.preset files
        """
        if self.unitfiles.user_mode():
            logg.warning("preset-all makes no sense in --user mode")
            return True
        units = self.unitfiles.match_units()
        return self.preset_units([unit for unit in units if fnmatched(unit, *modules)])
    def enablefolders(self, wanted: str) -> Iterable[str]:
        if self.unitfiles.user_mode():
            for folder in self.unitfiles.user_folders():
                yield self.default_enablefolder(wanted, folder)
        if TRUE:
            for folder in self.unitfiles.system_folders():
                yield self.default_enablefolder(wanted, folder)
    def enablefolder(self, wanted: str) -> str:
        if self.unitfiles.user_mode():
            user_folder = self.unitfiles.user_folder()
            return self.default_enablefolder(wanted, user_folder)
        else:
            return self.default_enablefolder(wanted)
    def default_enablefolder(self, wanted: str, basefolder: Optional[str] = None) -> str:
        basefolder = basefolder or self.unitfiles.system_folder()
        if not wanted:
            return wanted
        if not wanted.endswith(".wants"):
            wanted = wanted + ".wants"
        return os.path.join(basefolder, wanted)
    def enable_modules(self, *modules: str) -> bool:
        """ enable [UNIT]... -- enable these units """
        missing: List[str] = []
        units: List[str] = []
        for module in modules:
            matched = self.unitfiles.match_units(to_list(module))
            if not matched:
                missing.append(unit_of(module))
                continue
            for unit in matched:
                logg.debug("[enable] matched %s", unit)
                if unit not in units:
                    units += [unit]
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            # self.error |= NOT_FOUND
        return self.enable_units(units) and not missing
    def enable_units(self, units: List[str]) -> bool:
        self.wait_system()
        done = True
        for unit in units:
            if not self.enable_unit(unit):
                done = False
            elif self._now:
                self.start_unit(unit)
        return done
    def enable_unit(self, unit: str) -> bool:
        conf = self.unitfiles.load_conf(unit)
        if conf is None:
            logg.error("Unit %s not found.", unit)
            return False
        unit_file = conf.filename()
        if unit_file is None:
            logg.error("Unit file %s not found.", unit)
            return False
        if self.unitfiles.is_sysv_file(unit_file):
            if self.unitfiles.user_mode():
                logg.error("Initscript %s not for --user mode", unit)
                return False
            return self.enable_unit_sysv(unit_file)
        if self.unitfiles.not_user_conf(conf):
            logg.error("Unit %s not for --user mode", unit)
            return False
        return self.enable_unit_from(conf)
    def enable_unit_from(self, conf: SystemctlConf) -> bool:
        wanted = self.unitfiles.get_InstallTargets(conf)
        if not wanted and not self._force:
            logg.debug("%s has no target", conf.name())
            return False # "static" is-enabled
        source = conf.filename()
        if not source: # pragma: no cover (was checked before)
            logg.debug("%s has no real file", conf.name())
            return False
        targets = wanted or [self.get_default_target()]
        for target in targets:
            folder = self.enablefolder(target)
            logg.debug("WantedBy %s -> %s", target, folder)
            if self._root:
                folder = os_path(self._root, folder)
            if not os.path.isdir(folder):
                os.makedirs(folder)
            symlink = os.path.join(folder, conf.name())
            _f = self._force and "-f" or ""
            logg.info("ln -s %s %s %s", _f, strQ(source), strQ(symlink))
            if self._force and os.path.islink(symlink):
                os.remove(target)
            if not os.path.islink(symlink):
                os.symlink(source, symlink)
        return True
    def rc3_root_folder(self) -> str:
        old_folder = os_path(self._root, _rc3_boot_folder)
        new_folder = os_path(self._root, _rc3_init_folder)
        if os.path.isdir(old_folder): # pragma: no cover
            return old_folder
        return new_folder
    def rc5_root_folder(self) -> str:
        old_folder = os_path(self._root, _rc5_boot_folder)
        new_folder = os_path(self._root, _rc5_init_folder)
        if os.path.isdir(old_folder): # pragma: no cover
            return old_folder
        return new_folder
    def enable_unit_sysv(self, unit_file: str) -> bool:
        # a "multi-user.target"/rc3 is also started in /rc5
        rc3 = self._enable_unit_sysv(unit_file, self.rc3_root_folder())
        rc5 = self._enable_unit_sysv(unit_file, self.rc5_root_folder())
        return rc3 and rc5
    def _enable_unit_sysv(self, unit_file: str, rc_folder: str) -> bool:
        name = os.path.basename(unit_file)
        nameS = "S50"+name
        nameK = "K50"+name
        if not os.path.isdir(rc_folder):
            os.makedirs(rc_folder)
        # do not double existing entries
        for found in os.listdir(rc_folder):
            m = re.match(r"S\d\d(.*)", found) # match start files
            if m and m.group(1) == name:
                nameS = found
            m = re.match(r"K\d\d(.*)", found) # match stop files
            if m and m.group(1) == name:
                nameK = found
        target = os.path.join(rc_folder, nameS)
        if not os.path.exists(target):
            os.symlink(unit_file, target)
        target = os.path.join(rc_folder, nameK)
        if not os.path.exists(target):
            os.symlink(unit_file, target)
        return True
    def disable_modules(self, *modules: str) -> bool:
        """ disable [UNIT]... -- disable these units """
        missing: List[str] = []
        units: List[str] = []
        for module in modules:
            matched = self.unitfiles.match_units(to_list(module))
            if not matched:
                missing.append(unit_of(module))
                continue
            for unit in matched:
                if unit not in units:
                    units += [unit]
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            # self.error |= NOT_FOUND
        return self.disable_units(units) and not missing
    def disable_units(self, units: List[str]) -> bool:
        self.wait_system()
        done = True
        for unit in units:
            if not self.disable_unit(unit):
                done = False
            elif self._now:
                self.stop_unit(unit)
        return done
    def disable_unit(self, unit: str) -> bool:
        conf = self.unitfiles.load_conf(unit)
        if conf is None:
            logg.error("Unit %s not found.", unit)
            return False
        unit_file = conf.filename()
        if unit_file is None:
            logg.error("Unit file %s not found.", unit)
            return False
        if self.unitfiles.is_sysv_file(unit_file):
            if self.unitfiles.user_mode():
                logg.error("Initscript %s not for --user mode", unit)
                return False
            return self.disable_unit_sysv(unit_file)
        if self.unitfiles.not_user_conf(conf):
            logg.error("Unit %s not for --user mode", unit)
            return False
        return self.disable_unit_from(conf)
    def disable_unit_from(self, conf: SystemctlConf) -> bool:
        wanted = self.unitfiles.get_InstallTargets(conf)
        if not wanted and not self._force:
            logg.debug("%s has no target", conf.name())
            return False # "static" is-enabled
        targets = wanted or [self.get_default_target()]
        for target in targets:
            for folder in self.enablefolders(target):
                if self._root:
                    folder = os_path(self._root, folder)
                symlink = os.path.join(folder, conf.name())
                if os.path.exists(symlink):
                    try:
                        _f = self._force and "-f" or ""
                        logg.info("rm %s %s", _f, strQ(symlink))
                        if os.path.islink(symlink) or self._force:
                            os.remove(symlink)
                    except OSError as e:
                        logg.error("disable %s >> %s", symlink, e)
        return True
    def disable_unit_sysv(self, unit_file: str) -> bool:
        rc3 = self._disable_unit_sysv(unit_file, self.rc3_root_folder())
        rc5 = self._disable_unit_sysv(unit_file, self.rc5_root_folder())
        return rc3 and rc5
    def _disable_unit_sysv(self, unit_file: str, rc_folder: str) -> bool:
        # a "multi-user.target"/rc3 is also started in /rc5
        name = os.path.basename(unit_file)
        nameS = "S50"+name
        nameK = "K50"+name
        # do not forget the existing entries
        for found in os.listdir(rc_folder):
            m = re.match(r"S\d\d(.*)", found) # match start files
            if m and m.group(1) == name:
                nameS = found
            m = re.match(r"K\d\d(.*)", found) # match stop files
            if m and m.group(1) == name:
                nameK = found
        target = os.path.join(rc_folder, nameS)
        if os.path.exists(target):
            os.unlink(target)
        target = os.path.join(rc_folder, nameK)
        if os.path.exists(target):
            os.unlink(target)
        return True
    def is_enabled_sysv(self, unit_file: str) -> bool:
        name = os.path.basename(unit_file)
        target = os.path.join(self.rc3_root_folder(), "S50%s" % name)
        if os.path.exists(target):
            return True
        return False
    def is_enabled_modules(self, *modules: str) -> List[str]:
        """ is-enabled [UNIT]... -- check if these units are enabled
        returns True if any of them is enabled."""
        missing: List[str] = []
        units: List[str] = []
        for module in modules:
            matched = self.unitfiles.match_units(to_list(module))
            if not matched:
                missing.append(unit_of(module))
                continue
            for unit in matched:
                if unit not in units:
                    units += [unit]
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            # self.error |= NOT_FOUND
        return self.is_enabled_units(units) # and not missing
    def is_enabled_units(self, units: List[str]) -> List[str]:
        """ true if any is enabled, and a list of infos """
        result = False
        infos: List[str] = []
        for unit in units:
            infos += [self.enabled_unit(unit)]
            if self.is_enabled(unit):
                result = True
        if not result:
            self.error |= NOT_OK
        return infos
    def is_enabled(self, unit: str) -> bool:
        conf = self.unitfiles.load_conf(unit)
        if conf is None:
            logg.error("Unit %s not found.", unit)
            return False
        unit_file = conf.filename()
        if not unit_file:
            logg.error("Unit %s not found.", unit)
            return False
        if self.unitfiles.is_sysv_file(unit_file):
            return self.is_enabled_sysv(unit_file)
        state = self.get_enabled_from(conf)
        if state in ["enabled", "static"]:
            return True
        return False # ["disabled", "masked"]
    def enabled_unit(self, unit: str) -> str:
        conf = self.unitfiles.get_conf(unit)
        return self.enabled_from(conf)
    def enabled_from(self, conf: SystemctlConf) -> str:
        unit_file = strE(conf.filename())
        if self.unitfiles.is_sysv_file(unit_file):
            state = self.is_enabled_sysv(unit_file)
            if state:
                return "enabled"
            return "disabled"
        return self.get_enabled_from(conf)
    def get_enabled_from(self, conf: SystemctlConf) -> str:
        if conf.masked:
            return "masked"
        wanted = self.unitfiles.get_InstallTargets(conf)
        targets = wanted or [self.get_default_target()]
        for target in targets:
            for folder in self.enablefolders(target):
                if self._root:
                    folder = os_path(self._root, folder)
                target = os.path.join(folder, conf.name())
                if os.path.isfile(target):
                    return "enabled"
            if not wanted:
                return "static"
        return "disabled"
    def mask_modules(self, *modules: str) -> bool:
        """ mask [UNIT]... -- mask non-startable units """
        missing: List[str] = []
        units: List[str] = []
        for module in modules:
            matched = self.unitfiles.match_units(to_list(module))
            if not matched:
                missing.append(unit_of(module))
                continue
            for unit in matched:
                if unit not in units:
                    units += [unit]
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            self.error |= NOT_FOUND
        return self.mask_units(units) and not missing
    def mask_units(self, units: List[str]) -> bool:
        self.wait_system()
        done = True
        for unit in units:
            if not self.mask_unit(unit):
                done = False
        return done
    def mask_unit(self, unit: str) -> bool:
        unit_file = self.unitfiles.unit_file(unit)
        if not unit_file:
            logg.error("Unit %s not found.", unit)
            return False
        if self.unitfiles.is_sysv_file(unit_file):
            logg.error("Initscript %s can not be masked", unit)
            return False
        conf = self.unitfiles.get_conf(unit)
        if self.unitfiles.not_user_conf(conf):
            logg.error("Unit %s not for --user mode", unit)
            return False
        folder = self.mask_folder()
        if self._root:
            folder = os_path(self._root, folder)
        if not os.path.isdir(folder):
            os.makedirs(folder)
        target = os.path.join(folder, os.path.basename(unit_file))
        dev_null = _dev_null
        if TRUE:
            _f = self._force and "-f" or ""
            logg.debug("ln -s %s %s %s", _f, dev_null, strQ(target))
        if self._force and os.path.islink(target):
            os.remove(target)
        if not os.path.exists(target):
            os.symlink(dev_null, target)
            logg.info("Created symlink %s -> %s", strQ(target), dev_null)
            return True
        elif os.path.islink(target):
            logg.debug("mask symlink does already exist: %s", target)
            return True
        else:
            logg.error("mask target does already exist: %s", target)
            return False
    def mask_folder(self) -> str:
        for folder in self.mask_folders():
            if folder:
                return folder
        raise FileNotFoundError("did not find any systemd/system folder")
    def mask_folders(self) -> Iterable[str]:
        if self.unitfiles.user_mode():
            for folder in self.unitfiles.user_folders():
                yield folder
        if TRUE:
            for folder in self.unitfiles.system_folders():
                yield folder
    def unmask_modules(self, *modules: str) -> bool:
        """ unmask [UNIT]... -- unmask non-startable units """
        missing: List[str] = []
        units: List[str] = []
        for module in modules:
            matched = self.unitfiles.match_units(to_list(module))
            if not matched:
                missing.append(unit_of(module))
                continue
            for unit in matched:
                if unit not in units:
                    units += [unit]
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            self.error |= NOT_FOUND
        return self.unmask_units(units) and not missing
    def unmask_units(self, units: List[str]) -> bool:
        self.wait_system()
        done = True
        for unit in units:
            if not self.unmask_unit(unit):
                done = False
        return done
    def unmask_unit(self, unit: str) -> bool:
        unit_file = self.unitfiles.unit_file(unit)
        if not unit_file:
            logg.error("Unit %s not found.", unit)
            return False
        if self.unitfiles.is_sysv_file(unit_file):
            logg.error("Initscript %s can not be un/masked", unit)
            return False
        conf = self.unitfiles.get_conf(unit)
        if self.unitfiles.not_user_conf(conf):
            logg.error("Unit %s not for --user mode", unit)
            return False
        folder = self.mask_folder()
        if self._root:
            folder = os_path(self._root, folder)
        target = os.path.join(folder, os.path.basename(unit_file))
        if TRUE:
            _f = self._force and "-f" or ""
            logg.info("rm %s %s", _f, strQ(target))
        if os.path.islink(target):
            os.remove(target)
            return True
        elif not os.path.exists(target):
            logg.debug("Symlink did not exist anymore: %s", target)
            return True
        else:
            logg.warning("target is not a symlink: %s", target)
            return True
    def list_dependencies_modules(self, *modules: str) -> List[str]:
        """ list-dependencies [UNIT]... show the dependency tree"
        """
        missing: List[str] = []
        units: List[str] = []
        for module in modules:
            matched = self.unitfiles.match_units(to_list(module))
            if not matched:
                missing.append(unit_of(module))
                continue
            for unit in matched:
                if unit not in units:
                    units += [unit]
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            # self.error |= NOT_FOUND
        return self.list_dependencies_units(units) # and not missing
    def list_dependencies_units(self, units: List[str]) -> List[str]:
        result: List[str] = []
        for unit in units:
            if result:
                result += ["", ""]
            result += self.list_dependencies_unit(unit)
        return result
    def list_dependencies_unit(self, unit: str) -> List[str]:
        result: List[str] = []
        for line in self.unitfiles.list_dependencies(unit, ""):
            result += [line]
        return result
    def list_start_dependencies_modules(self, *modules: str) -> List[Tuple[str, str]]:
        """ list-start-dependencies [UNIT]... show the dependency tree (experimental)"
        """
        return self.unitfiles.list_start_dependencies_units(list(modules))
    def daemon_reload_target(self) -> bool:
        """ daemon-reload reload does will only check the service files here.
            The returncode will tell the number of warnings,
            and it is over 100 if it can not continue even
            for the relaxed systemctl.py style of execution. """
        if self._now:
            logg.debug("loop_sleep=%s", self.loop_sleep)
        errors = 0
        for unit in self.unitfiles.match_units():
            conf = None
            try:
                conf = self.unitfiles.get_conf(unit)
            except OSError as e:
                filename = conf.filename() if conf else unit
                logg.error("%s: can not read unit file %s >> %s", unit, strQ(filename), e)
                continue
            errors += self.unitfiles.syntax_check(conf)
        if errors:
            logg.warning(" (%s) found %s problems", errors, errors % 100)
        return True # errors
    def show_modules(self, *modules: str) -> List[str]:
        """ show [UNIT]... -- Show properties of one or more units
           Show properties of one or more units (or the manager itself).
           If no argument is specified, properties of the manager will be
           shown. If a unit name is specified, properties of the unit is
           shown. By default, empty properties are suppressed. Use --all to
           show those too. To select specific properties to show, use
           --property=. Use --value to show only the values without
           the "NAME=" of the properties. This command is intended to be used whenever
           computer-parsable output is required. Use status if you are looking
           for formatted human-readable output.
           /
           NOTE: only a subset of properties is implemented """
        notfound: List[str] = []
        units: List[str] = []
        missing: List[str] = []
        for module in modules:
            matched = self.unitfiles.match_units(to_list(module))
            if not matched:
                missing.append(unit_of(module))
                units += [module]
                continue
            for unit in matched:
                if unit not in units:
                    units += [unit]
        if missing:
            logg.error("Unit %s not found.", " and ".join(missing))
            # self.error |= NOT_FOUND
        return self.show_units(units) + notfound # and not missing
    def show_units(self, units: List[str]) -> List[str]:
        logg.debug("show --property=%s", ",".join(self._only_property))
        result: List[str] = []
        for unit in units:
            if result:
                result += [""]
            for var, value in self.show_unit_items(unit):
                if self._only_property:
                    if var not in self._only_property:
                        continue
                else:
                    if not value and not self._show_all:
                        continue
                if self._show_value:
                    result += [value]
                else:
                    result += ["%s=%s" % (var, value)]
        return result
    def show_unit_items(self, unit: str) -> Iterable[Tuple[str, str]]:
        """ __show_unit_items [UNIT] -- show properties of a unit.
        """
        logg.info("try read unit %s", unit)
        conf = self.unitfiles.get_conf(unit)
        for entry in self.each_unit_items(unit, conf):
            yield entry
    def each_unit_items(self, unit: str, conf: SystemctlConf) -> Iterable[Tuple[str, str]]:
        loaded = conf.is_loaded()
        if not loaded:
            loaded = "not-loaded"
            if "NOT-FOUND" in self.unitfiles.get_Description(conf):
                loaded = "not-found"
        names = {unit: 1, conf.name(): 1}
        yield "Id", conf.name()
        yield "Names", " ".join(sorted(names.keys()))
        yield "Description", self.unitfiles.get_Description(conf) # conf.get(Unit, "Description")
        yield "PIDFile", self.get_pid_file(conf) # not self.pid_file_from w/o default location
        yield "PIDFilePath", self.pid_file_from(conf)
        yield "MainPID", strE(self.active_pid_from(conf))            # status["MainPID"] or PIDFile-read
        yield "SubState", self.get_substate_from(conf) or "unknown"  # status["SubState"] or notify-result
        yield "ActiveState", self.get_active_from(conf) or "unknown" # status["ActiveState"]
        yield "LoadState", loaded
        yield "UnitFileState", self.enabled_from(conf)
        yield "StatusFile", self.get_StatusFile(conf)
        yield "StatusFilePath", self.get_status_file_from(conf)
        yield "JournalFile", self.journal.get_log(conf)
        yield "JournalFilePath", self.journal.get_log_from(conf)
        yield "NotifySocket", self.get_notify_socket_from(conf)
        yield "User", self.unitfiles.get_User(conf) or ""
        yield "Group", self.unitfiles.get_Group(conf) or ""
        yield "SupplementaryGroups", " ".join(self.unitfiles.get_SupplementaryGroups(conf))
        yield "TimeoutStartUSec", seconds_to_time(self.unitfiles.get_TimeoutStartSec(conf))
        yield "TimeoutStopUSec", seconds_to_time(self.unitfiles.get_TimeoutStopSec(conf))
        yield "NeedDaemonReload", "no"
        yield "SendSIGKILL", strYes(self.unitfiles.get_SendSIGKILL(conf))
        yield "SendSIGHUP", strYes(self.unitfiles.get_SendSIGHUP(conf))
        yield "KillMode", strE(self.unitfiles.get_KillMode(conf))
        yield "KillSignal", strE(self.unitfiles.get_KillSignal(conf))
        yield "StartLimitBurst", strE(self.unitfiles.get_StartLimitBurst(conf))
        yield "StartLimitIntervalSec", seconds_to_time(self.unitfiles.get_StartLimitIntervalSec(conf))
        yield "RestartSec", seconds_to_time(self.unitfiles.get_RestartSec(conf))
        yield "RemainAfterExit", strYes(self.unitfiles.get_RemainAfterExit(conf))
        yield "WorkingDirectory", strE(self.unitfiles.get_WorkingDirectory(conf))
        env_parts = []
        for env_part in conf.getlist(Service, "Environment", []):
            env_parts.append(self.unitfiles.expand_special(env_part, conf))
        if env_parts:
            yield "Environment", " ".join(env_parts)
        env_files = []
        for env_file in conf.getlist(Service, "EnvironmentFile", []):
            env_files.append(self.unitfiles.expand_special(env_file, conf))
        if env_files:
            yield "EnvironmentFile", " ".join(env_files)
    #
    def default_services_modules(self, *modules: str) -> List[str]:
        """ default-services -- show the default services
            This is used internally to know the list of service to be started in the 'get-default'
            target runlevel when the container is started through default initialisation. It will
            ignore a number of services - use '--all' to show a longer list of services and
            use '--all --force' if not even a minimal filter shall be used.
        """
        results: List[str] = []
        targets = modules or [self.get_default_target()]
        # some values are constants from the .service files while others represent runtime data:
        runtimeprops = {"enabled": "UnitFileState", "active": "ActiveState", "phase": "SubState", "pid": "MainPID"}
        now = _now or max(1, len([want for want in self._only_property if want in runtimeprops.keys() or want in runtimeprops.values()])) # pylint: disable=consider-iterating-dictionary
        for target in targets:
            units = self.target_default_services(target)
            logg.debug(" %s # %s", " ".join(units), target)
            for unit in units:
                if unit not in results:
                    line = unit
                    shown: Dict[str, str] = {}
                    if now > 1:
                        try:
                            from subprocess import getoutput
                            show_unit = [line.strip() for line in getoutput(F"systemctl show {unit}").splitlines()]
                            for showline in show_unit:
                                if "=" in showline:
                                    key, val = showline.split("=", 1)
                                    shown[key] = val
                        except Exception as e: # pylint: disable=broad-exception-caught
                            logg.info("systemctl show failed: %s", e)
                            # shown = dict([(statename, statevalue) for statename, statevalue in self.show_unit_items(unit)])
                            shown = { statename: statevalue for statename, statevalue in self.show_unit_items(unit) }
                    elif now:
                        # shown = dict([(statename, statevalue) for statename, statevalue in self.show_unit_items(unit)])
                        shown = { statename: statevalue for statename, statevalue in self.show_unit_items(unit) }
                    for prop in self._only_property:
                        val = self.unit_property(unit, prop)
                        if prop in runtimeprops and prop in shown:
                            val = shown[prop]
                        elif prop in runtimeprops and runtimeprops[prop] in shown:
                            val = shown[runtimeprops[prop]]
                        line = line + "\t" + val
                    results.append(line)
        return results
    def unit_property(self, unit: str, prop: str) -> str:
        conf = self.unitfiles.get_conf(unit)
        if prop in ("name", "names", "list"):
            return unit
        if prop in ("path", "file", "files"):
            return conf.filename() or NIX
        val = conf.get("Unit", prop, NIX)
        if val is NIX:
            if unit.endswith(".service"):
                val = conf.get("Service", prop, NIX)
            elif unit.endswith(".target"):
                val = conf.get("Target", prop, NIX)
            elif unit.endswith(".Socket"):
                val = conf.get("Socket", prop, NIX)
        if val is NIX:
            logg.info("no property '%s' for default-service '%s'", prop, unit)
            return NIX
        else:
            return "'" + val.replace("'", "''") + "'"
    def target_default_services(self, target: Optional[str] = None, sysv: str = "S") -> List[str]:
        """ get the default services for a target - this will ignore a number of services,
            use '--all' and --force' to get more services.
        """
        self.unitfiles.fixed_preset_ignores(self._show_all, self._force)
        default_target = target or self.get_default_target()
        enabled = self.enabled_target_services(default_target, sysv)
        self.unitfiles.fixed_preset_ignores_default()
        return enabled
    def enabled_target_services(self, target: str, sysv: str = "S") -> List[str]:
        units: List[str] = []
        if self.unitfiles.user_mode():
            targetlist = self.unitfiles.get_target_list(target)
            logg.debug("check for %s user services : %s", target, targetlist)
            for targets in targetlist:
                for unit in self.enabled_target_user_local_units(targets, ".target"):
                    if unit not in units:
                        units.append(unit)
            for targets in targetlist:
                for unit in self.required_target_units(targets, ".socket"):
                    if unit not in units:
                        units.append(unit)
            for targets in targetlist:
                for unit in self.enabled_target_user_local_units(targets, ".socket"):
                    if unit not in units:
                        units.append(unit)
            for targets in targetlist:
                for unit in self.required_target_units(targets, ".service"):
                    if unit not in units:
                        units.append(unit)
            for targets in targetlist:
                for unit in self.enabled_target_user_local_units(targets, ".service"):
                    if unit not in units:
                        units.append(unit)
            for targets in targetlist:
                for unit in self.enabled_target_user_system_units(targets, ".service"):
                    if unit not in units:
                        units.append(unit)
        else:
            targetlist = self.unitfiles.get_target_list(target)
            logg.debug("check for %s system services: %s", target, targetlist)
            for targets in targetlist:
                for unit in self.enabled_target_configured_system_units(targets, ".target"):
                    logg.log(DEBUG_TARGET_LIST, "%s configured %s [target]", targets, units)
                    if unit not in units:
                        units.append(unit)
            for targets in targetlist:
                for unit in self.required_target_units(targets, ".socket"):
                    logg.log(DEBUG_TARGET_LIST, "%s required %s [socket]", targets, units)
                    if unit not in units:
                        units.append(unit)
            for targets in targetlist:
                for unit in self.enabled_target_installed_system_units(targets, ".socket"):
                    logg.log(DEBUG_TARGET_LIST, "%s installed %s [sockert]", targets, units)
                    if unit not in units:
                        units.append(unit)
            for targets in targetlist:
                for unit in self.required_target_units(targets, ".service"):
                    logg.log(DEBUG_TARGET_LIST, "%s required %s [service]", targets, units)
                    if unit not in units:
                        units.append(unit)
            for targets in targetlist:
                for unit in self.enabled_target_installed_system_units(targets, ".service"):
                    logg.log(DEBUG_TARGET_LIST, "%s installed %s [service]", targets, units)
                    if unit not in units:
                        units.append(unit)
            for targets in targetlist:
                for unit in self.enabled_target_sysv_units(targets, sysv):
                    logg.log(DEBUG_TARGET_LIST, "%s enabled %s [sysv]", targets, units)
                    if unit not in units:
                        units.append(unit)
        return units
    def enabled_target_user_local_units(self, target: str, unit_kind: str = ".service") -> List[str]:
        units: List[str] = []
        for basefolder in self.unitfiles.user_folders():
            if not basefolder:
                continue
            folder = self.default_enablefolder(target, basefolder)
            if self._root:
                folder = os_path(self._root, folder)
            if os.path.isdir(folder):
                for unit in sorted(os.listdir(folder)):
                    path = os.path.join(folder, unit)
                    if os.path.isdir(path):
                        continue
                    if self.unitfiles.ignored_unit(unit) or self.unitfiles.masked_unit(unit):
                        continue # ignore
                    if unit.endswith(unit_kind):
                        units.append(unit)
        return units
    def enabled_target_user_system_units(self, target: str, unit_kind: str = ".service") -> List[str]:
        units: List[str] = []
        for basefolder in self.unitfiles.system_folders():
            if not basefolder:
                continue
            folder = self.default_enablefolder(target, basefolder)
            if self._root:
                folder = os_path(self._root, folder)
            if os.path.isdir(folder):
                for unit in sorted(os.listdir(folder)):
                    path = os.path.join(folder, unit)
                    if os.path.isdir(path):
                        continue
                    if self.unitfiles.ignored_unit(unit) or self.unitfiles.masked_unit(unit):
                        continue # ignore
                    if unit.endswith(unit_kind):
                        conf = self.unitfiles.load_conf(unit)
                        if conf is None:
                            pass
                        elif self.unitfiles.not_user_conf(conf):
                            pass
                        else:
                            units.append(unit)
        return units
    def enabled_target_installed_system_units(self, target: str, unit_type: str = ".service") -> List[str]:
        units: List[str] = []
        for basefolder in self.unitfiles.system_folders():
            if not basefolder:
                continue
            folder = self.default_enablefolder(target, basefolder)
            if self._root:
                folder = os_path(self._root, folder)
            if os.path.isdir(folder):
                for unit in sorted(os.listdir(folder)):
                    path = os.path.join(folder, unit)
                    if os.path.isdir(path):
                        continue
                    if self.unitfiles.ignored_unit(unit) or self.unitfiles.masked_unit(unit):
                        continue # ignore
                    if unit.endswith(unit_type):
                        units.append(unit)
        return units
    def enabled_target_configured_system_units(self, target: str, unit_type: str = ".service") -> List[str]:
        units: List[str] = []
        if TRUE:
            folder = self.default_enablefolder(target)
            if self._root:
                folder = os_path(self._root, folder)
            if os.path.isdir(folder):
                for unit in sorted(os.listdir(folder)):
                    path = os.path.join(folder, unit)
                    if os.path.isdir(path):
                        continue
                    if self.unitfiles.ignored_unit(unit) or self.unitfiles.masked_unit(unit):
                        continue # ignore
                    if unit.endswith(unit_type):
                        units.append(unit)
        return units
    def enabled_target_sysv_units(self, target: str, sysv: str = "S") -> List[str]:
        units: List[str] = []
        folders: List[str] = []
        if target in ["multi-user.target", self.DefaultUnit]:
            folders += [self.rc3_root_folder()]
        if target in ["graphical.target"]:
            folders += [self.rc5_root_folder()]
        for folder in folders:
            if not os.path.isdir(folder):
                logg.debug("non-existent %s", folder)
                continue
            for unit in sorted(os.listdir(folder)):
                path = os.path.join(folder, unit)
                if os.path.isdir(path):
                    continue
                m = re.match(sysv+r"\d\d(.*)", unit)
                if m:
                    service = m.group(1)
                    unit = service + ".service"
                    if unit in self.unitfiles._file_for_unit:
                        # If a service does not exist as systemd service then the systemd-sysv-generator may generate
                        # one from the init.d script, so if both exist then the sysv init.d script is ignored.
                        logg.info("sysv ignored as systemd descriptor exists (you need to clean up the system)")
                        continue
                    if self.unitfiles.ignored_unit(unit) or self.unitfiles.masked_unit(unit):
                        continue # ignore
                    units.append(unit)
        return units
    def required_target_units(self, target: str, unit_type: str) -> List[str]:
        units: List[str] = []
        deps = self.unitfiles.get_required_dependencies(target)
        for unit in sorted(deps):
            if self.unitfiles.ignored_unit(unit) or self.unitfiles.masked_unit(unit):
                continue # ignore
            if unit.endswith(unit_type):
                if unit not in units:
                    units.append(unit)
        return units
    def default_system(self, arg: bool = True) -> bool:
        """ default -- start units for default system level
            This will go through the enabled services in the default 'multi-user.target'.
            However some services are ignored as being known to be installation garbage
            from unintended services. Use '--all' so start all of the installed services
            and with '--all --force' even those services that are otherwise wrong.
            /// SPECIAL: with --now or --init the init-loop is run and afterwards
                a system_halt is performed with the enabled services to be stopped."""
        self.sysinit_status(SubState = "initializing")
        logg.info("system default requested - %s", arg)
        init = self._now or self.init_mode
        return self.start_system_default(init = init)
    def start_system_default(self, init: int = 0) -> bool:
        """ detect the default.target services and start them.
            When --init is given then the init-loop is run and
            the services are stopped again by 'systemctl halt'."""
        target = self.get_default_target()
        services = self.start_target_system(target, init)
        logg.info("%s system is up", target)
        if init:
            logg.info("init-loop start")
            sig = self.init_loop_until_stop(services)
            logg.info("init-loop %s", sig)
            self.stop_system_default()
        return not not services
    def start_target_system(self, target: str, init: int = False) -> List[str]:
        services = self.target_default_services(target, "S")
        self.sysinit_status(SubState = "starting")
        self.start_units(services)
        return services
    def do_start_target_from(self, conf: SystemctlConf) -> bool:
        target = conf.name()
        # services = self.start_target_system(target)
        services = self.target_default_services(target, "S")
        units = [service for service in services if not self.is_running_unit(service)]
        logg.debug("start %s is starting %s from %s", target, units, services)
        return self.start_units(units)
    def stop_system_default(self) -> bool:
        """ detect the default.target services and stop them.
            This is commonly run through 'systemctl halt' or
            at the end of a 'systemctl --init default' loop."""
        target = self.get_default_target()
        services = self.stop_target_system(target)
        logg.info("[%s] system is down", target)
        return not not services
    def stop_target_system(self, target: str) -> List[str]:
        services = self.target_default_services(target, "K")
        self.sysinit_status(SubState = "stopping")
        self.stop_units(services)
        return services
    def do_stop_target_from(self, conf: SystemctlConf) -> bool:
        target = conf.name()
        # services = self.stop_target_system(target)
        services = self.target_default_services(target, "K")
        units = [service for service in services if self.is_running_unit(service)]
        logg.debug("stop %s is stopping %s from %s", target, units, services)
        return self.stop_units(units)
    def do_reload_target_from(self, conf: SystemctlConf) -> bool:
        target = conf.name()
        return self.reload_target_system(target)
    def reload_target_system(self, target: str) -> bool:
        services = self.target_default_services(target, "S")
        units = [service for service in services if self.is_running_unit(service)]
        return self.reload_units(units)
    def halt_target(self, arg: bool = True) -> bool:
        """ halt -- stop units from default system level """
        logg.info("system halt requested - %s", arg)
        done = self.stop_system_default()
        try:
            os.kill(1, signal.SIGQUIT) # exit init-loop on no_more_procs
        except OSError as e:
            logg.warning("SIGQUIT to init-loop on PID-1 >> %s", e)
        return done
    def system_get_default(self) -> str:
        """ get current default run-level"""
        return self.get_default_target()
    def get_targets_folder(self) -> str:
        return os_path(self._root, self.mask_folder())
    def get_default_target_file(self) -> str:
        targets_folder = self.get_targets_folder()
        return os.path.join(targets_folder, self.DefaultUnit)
    def get_default_target(self, default_target: Optional[str] = None) -> str:
        """ get-default -- get current default run-level"""
        current = default_target or self.DefaultTarget
        default_target_file = self.get_default_target_file()
        if os.path.islink(default_target_file):
            current = os.path.basename(os.readlink(default_target_file))
        return current
    def set_default_modules(self, *modules: str) -> str:
        """set-default [UNIT] -- set current default run-level"""
        if not modules:
            logg.debug(".. no runlevel given")
            self.error |= NOT_OK
            return "Too few arguments"
        current = self.get_default_target()
        default_target_file = self.get_default_target_file()
        msg = ""
        for module in modules:
            if module == current:
                continue
            targetfile = None
            for targetname, targetpath in self.unitfiles.each_target_file():
                if targetname == module:
                    targetfile = targetpath
            if not targetfile:
                self.error |= NOT_OK | NOT_ACTIVE # 3
                msg = "No such runlevel %s" % (module)
                continue
            #
            if os.path.islink(default_target_file):
                os.unlink(default_target_file)
            if not os.path.isdir(os.path.dirname(default_target_file)):
                os.makedirs(os.path.dirname(default_target_file))
            os.symlink(targetfile, default_target_file)
            msg = "Created symlink from %s -> %s" % (default_target_file, targetfile)
            logg.debug("%s", msg)
        return msg
    def init_modules(self, *modules: str) -> bool:
        """ init [UNIT*] -- init loop: '--init default' or '--init start UNIT*'
        The systemctl init service will start the enabled 'default' services,
        and then wait for any  zombies to be reaped. When a SIGINT is received
        then a clean shutdown of the enabled services is ensured. A Control-C in
        in interactive mode will also run 'stop' on all the enabled services. //
        When a UNIT name is given then only that one is started instead of the
        services in the 'default.target'. Using 'init UNIT' is better than
        '--init start UNIT' because the UNIT is also stopped cleanly even when
        it was never enabled in the system.
        /// SPECIAL: when using --now then only the init-loop is started,
        with the reap-zombies function and waiting for an interrupt.
        (and no unit is started/stoppped wether given or not).
        """
        if self._now:
            result = self.init_loop_until_stop([])
            return not not result
        if not modules:
            # like 'systemctl --init default'
            if self._now or self._show_all:
                logg.debug("init default --now --all => no_more_procs")
                self.exit_mode = EXIT_NO_PROCS_LEFT
            return self.start_system_default(init = True)
        #
        # otherwise quit when all the init-services have died
        self.exit_mode = EXIT_NO_SERVICES_LEFT
        if self._now or self._show_all:
            logg.debug("init services --now --all => no_more_procs")
            self.exit_mode = EXIT_NO_PROCS_LEFT
        missing: List[str] = []
        units: List[str] = []
        for module in modules:
            matched = self.unitfiles.match_units(to_list(module))
            if not matched:
                missing.append(unit_of(module))
                continue
            for unit in matched:
                if unit not in units:
                    units += [unit]
        if missing:
            logg.debug("Unit %s not found.", " and ".join(missing))
            # self.error |= NOT_FOUND
        logg.info("init %s -> start %s", ",".join(modules), ",".join(units))
        done = self.start_units(units, init = True)
        logg.info("-- init is done")
        return done # and not missing
    def restart_failed_units(self, units: List[str], maximum: Optional[int] = None) -> List[str]:
        """ This function will restart failed units.
        /
        NOTE that with standard settings the LimitBurst implementation has no effect. If
        the InitLoopSleep is ticking at the Default of 5sec and the LimitBurst Default
        is 5x within a Default 10secs time frame then within those 10sec only 2 loop
        rounds have come here checking for possible restarts. You can directly shorten
        the interval ('-c InitLoopSleep=1') or have it indirectly shorter from the
        service descriptor's RestartSec ("RestartSec=2s").
        """
        me = os.getpid()
        maximum = maximum or DefaultStartLimitIntervalSec
        restartDelay = MinimumYield
        for unit in units:
            now = time.monotonic()
            try:
                conf = self.unitfiles.load_conf(unit)
                if not conf:
                    continue
                restartPolicy = conf.get(Service, "Restart", "no")
                if restartPolicy in ["no", "on-success"]:
                    logg.debug("[%s] [%s] Current NoCheck (Restart=%s)", me, unit, restartPolicy)
                    continue
                restartSec = self.unitfiles.get_RestartSec(conf)
                if restartSec == 0:
                    if self.loop_sleep > 1:
                        logg.warning("[%s] set loop_sleep from %ss to 1 (caused by RestartSec=0!)",
                                     unit, self.loop_sleep)
                        self.loop_sleep = 1
                elif restartSec > 0.9 and restartSec < self.loop_sleep:
                    restartSleep = int(restartSec + 0.2)
                    if restartSleep < self.loop_sleep:
                        logg.warning("[%s] set loop_sleep from %ss to %s (caused by RestartSec=%.3fs)",
                                     unit, self.loop_sleep, restartSleep, restartSec)
                        self.loop_sleep = restartSleep
                isUnitState = self.get_active_from(conf)
                isUnitFailed = isUnitState in ["failed"]
                logg.debug("[%s] [%s] Current Status: %s (%s)", me, unit, isUnitState, isUnitFailed)
                if not isUnitFailed:
                    if unit in self._restart_failed_units:
                        del self._restart_failed_units[unit]
                    continue
                limitBurst = self.unitfiles.get_StartLimitBurst(conf)
                limitSecs = self.unitfiles.get_StartLimitIntervalSec(conf)
                if limitBurst > 1 and limitSecs >= 1:
                    try:
                        if unit not in self._restarted_unit:
                            self._restarted_unit[unit] = []
                            # we want to register restarts from now on
                        restarted = self._restarted_unit[unit]
                        logg.debug("[%s] [%s] Current limitSecs=%ss limitBurst=%sx (restarted %sx)",
                                   me, unit, limitSecs, limitBurst, len(restarted))
                        oldest = 0.
                        interval = 0.
                        if len(restarted) >= limitBurst:
                            logg.debug("[%s] [%s] restarted %s",
                                       me, unit, ["%.3fs" % (t - now) for t in restarted])
                            while len(restarted):
                                oldest = restarted[0]
                                interval = time.monotonic() - oldest
                                if interval > limitSecs:
                                    restarted = restarted[1:]
                                    continue
                                break
                            self._restarted_unit[unit] = restarted
                            logg.debug("[%s] [%s] ratelimit %s",
                                       me, unit, ["%.3fs" % (t - now) for t in restarted])
                            # all values in restarted have a time below limitSecs
                        if len(restarted) >= limitBurst:
                            logg.info("[%s] [%s] Blocking Restart - oldest %s is %s ago (allowed %s)",
                                      me, unit, oldest, interval, limitSecs)
                            self.write_status_from(conf, AS="error")
                            unit = "" # dropped out
                            continue
                    except OSError as e:
                        logg.error("[%s] burst exception >> %s", unit, e)
                if unit: # not dropped out
                    if unit not in self._restart_failed_units:
                        self._restart_failed_units[unit] = now + restartSec
                        logg.debug("[%s] [%s] restart scheduled in %+.3fs",
                                   me, unit, (self._restart_failed_units[unit] - now))
            except Exception as e: # pylint: disable=broad-exception-caught
                logg.error("[%s] [%s] An error occurred while restart checking >> %s", me, unit, e)
        if not self._restart_failed_units:
            self.error |= NOT_OK
            return []
        # NOTE: this function is only called from InitLoop when "running"
        # let's check if any of the restart_units has its restartSec expired
        now = time.monotonic()
        restart_done: List[str] = []
        logg.debug("[%s] Restart checking  %s",
                   me, ["%+.3fs" % (t - now) for t in self._restart_failed_units.values()])
        for unit in sorted(self._restart_failed_units):
            restartAt = self._restart_failed_units[unit]
            if restartAt > now:
                continue
            restart_done.append(unit)
            try:
                conf = self.unitfiles.load_conf(unit)
                if not conf:
                    continue
                isUnitState = self.get_active_from(conf)
                isUnitFailed = isUnitState in ["failed"]
                logg.debug("[%s] [%s] Restart Status: %s (%s)", me, unit, isUnitState, isUnitFailed)
                if isUnitFailed:
                    logg.debug("[%s] [%s] --- restarting failed unit...", me, unit)
                    self.restart_unit(unit)
                    logg.debug("[%s] [%s] --- has been restarted.", me, unit)
                    if unit in self._restarted_unit:
                        self._restarted_unit[unit].append(time.monotonic())
            except Exception as e: # pylint: disable=broad-exception-caught
                logg.error("[%s] [%s] An error occurred while restarting >> %s", me, unit, e)
        for unit in restart_done:
            if unit in self._restart_failed_units:
                del self._restart_failed_units[unit]
        logg.debug("[%s] Restart remaining %s",
                   me, ["%+.3fs" % (t - now) for t in self._restart_failed_units.values()])
        return restart_done

    def init_loop_until_stop(self, units: List[str]) -> Optional[str]:
        """ this is the init-loop - it checks for any zombies to be reaped and
            waits for an interrupt. When a SIGTERM /SIGINT /Control-C signal
            is received then the signal name is returned. Any other signal will
            just raise an Exception like one would normally expect. As a special
            the 'systemctl halt' emits SIGQUIT which puts it into no_more_procs mode."""
        signal.signal(signal.SIGQUIT, lambda signum, frame: ignore_signals_and_raise_keyboard_interrupt("SIGQUIT"))
        signal.signal(signal.SIGINT, lambda signum, frame: ignore_signals_and_raise_keyboard_interrupt("SIGINT"))
        signal.signal(signal.SIGTERM, lambda signum, frame: ignore_signals_and_raise_keyboard_interrupt("SIGTERM"))
        result: Optional[str] = None
        #
        self.journal.start_log_files(units)
        logg.debug("[init] start listen")
        listen = SystemctlListenThread(self)
        logg.debug("[init] starts listen")
        listen.start()
        logg.debug("[init] started listen")
        self.sysinit_status(ActiveState = "active", SubState = "running")
        lasttime= time.monotonic()
        while True:
            try:
                logg.log(DEBUG_INITLOOP, "DONE InitLoop (sleep %ss)", self.loop_sleep)
                sleep_sec = self.loop_sleep - (time.monotonic() - lasttime)
                if sleep_sec < MinimumYield:
                    sleep_sec = MinimumYield
                sleeping = sleep_sec
                while sleeping > 2:
                    time.sleep(1) # accept signals atleast every second
                    sleeping = self.loop_sleep - (time.monotonic() - lasttime)
                    if sleeping < MinimumYield:
                        sleeping = MinimumYield
                        break
                time.sleep(sleeping) # remainder waits less that 2 seconds
                lasttime = time.monotonic()
                self.loop_lock.acquire()
                logg.log(DEBUG_INITLOOP, "[init] NEXT (after %ss)", sleep_sec)
                self.journal.read_log_files(units)
                logg.log(DEBUG_INITLOOP, "[init] reap zombies - check current processes")
                running = self.reap_zombies()
                logg.log(DEBUG_INITLOOP, "[init] reap zombies - init-loop found %s running procs", running)
                if self.exit_mode & EXIT_NO_SERVICES_LEFT:
                    active = []
                    for unit in units:
                        conf = self.unitfiles.load_conf(unit)
                        if not conf:
                            continue
                        if self.is_active_from(conf):
                            active.append(unit)
                    if not active:
                        logg.info("[init] no more services - exit init-loop")
                        break
                    elif NEVER:
                        logg.debug("[init] active services - %s", " and ".join(active))
                if self.exit_mode & EXIT_NO_PROCS_LEFT:
                    if not running:
                        logg.info("[init] no more procs - exit init-loop")
                        break
                if RESTART_FAILED_UNITS:
                    self.restart_failed_units(units)
                self.loop_lock.release()
            except KeyboardInterrupt as e:
                if e.args and e.args[0] == "SIGQUIT":
                    # the original systemd puts a coredump on that signal.
                    logg.info("[init] SIGQUIT - switch to no more procs check")
                    self.exit_mode = EXIT_NO_PROCS_LEFT
                    continue
                signal.signal(signal.SIGTERM, signal.SIG_DFL)
                signal.signal(signal.SIGINT, signal.SIG_DFL)
                logg.info("[init] interrupted - exit init-loop")
                result = str(e) or "STOPPED"
                break
            except Exception as e: # pylint: disable=broad-exception-caught # FIXME: level up
                logg.info("[init] interrupted >> %s", e)
                raise
        self.sysinit_status(ActiveState = None, SubState = "degraded")
        try:
            self.loop_lock.release() # may be already unlocked here
        except (OSError, RuntimeError, threading.ThreadError) as e:
            logg.debug("[init] loop_lock release %s >> %s", type(e), e)
        except Exception as e:  # pylint: disable=broad-exception-caught
            logg.error("[init] loop_lock release %s >> %s", type(e), e)
        listen.stop()
        listen.join(2)
        self.journal.read_log_files(units)
        self.journal.read_log_files(units)
        self.journal.stop_log_files(units)
        logg.debug("[init] done - init loop")
        return result
    def reap_zombies_target(self) -> str:
        """ reap-zombies -- check to reap children (internal) """
        running = self.reap_zombies()
        return F"remaining {running} process"
    def reap_zombies(self) -> int:
        """ check to reap children """
        selfpid = os.getpid()
        running = 0
        for pid_entry in os.listdir(_proc_pid_dir):
            pid = to_intN(pid_entry)
            if pid is None:
                continue
            if pid == selfpid:
                continue
            proc_status = _proc_pid_status.format(**locals())
            if os.path.isfile(proc_status):
                zombie = False
                ppid = -1
                try:
                    with open(proc_status) as f:
                        for line in f:
                            m = re.match(r"State:\s*Z.*", line)
                            if m:
                                zombie = True
                            m = re.match(r"PPid:\s*(\d+)", line)
                            if m:
                                ppid = int(m.group(1))
                except IOError as e:
                    logg.warning("%s >> %s", proc_status, e)
                    continue
                if zombie and ppid == os.getpid():
                    logg.info("reap zombie %s", pid)
                    try: os.waitpid(pid, os.WNOHANG)
                    except OSError as e:
                        logg.warning("reap zombie %s: %s", pid, e.strerror)
            if os.path.isfile(proc_status):
                if pid > 1:
                    running += 1
        return running # except PID 0 and PID 1
    def sysinit_status(self, **status: Optional[str]) -> None:
        conf = self.sysinit_target()
        self.write_status_from(conf, **status)
    def sysinit_target(self) -> SystemctlConf:
        if not self._sysinit_target:
            self._sysinit_target = self.unitfiles.default_conf(SysInitTarget, "System Initialization")
        assert self._sysinit_target is not None
        return self._sysinit_target
    def is_system_running(self) -> str:
        """ is-system-running -- show sysinit status (substate) """
        conf = self.sysinit_target()
        if not self.is_running_unit_from(conf):
            time.sleep(MinimumYield)
        if not self.is_running_unit_from(conf):
            return "offline"
        status = self.read_status_from(conf)
        return status.get("SubState", "unknown")
    def is_system_running_info(self) -> Optional[str]:
        state = self.is_system_running()
        if state not in ["running"]:
            self.error |= NOT_OK # 1
        if self._quiet:
            return None
        return state
    def wait_system(self, target: Optional[str] = None) -> None:
        target = target or SysInitTarget
        for attempt in range(int(SysInitWait)):
            state = self.is_system_running()
            if "init" in state:
                if target in [SysInitTarget, "basic.target"]:
                    logg.info("[%s] %s system not initialized - wait", target, delayed(attempt))
                    time.sleep(1)
                    continue
            if "start" in state or "stop" in state:
                if target in ["basic.target"]:
                    logg.info("[%s] %s system not running - wait", target, delayed(attempt))
                    time.sleep(1)
                    continue
            if "running" not in state:
                logg.info("[%s] %s system is %s -- ready", target, delayed(attempt), state)
            break
    def is_running_unit_from(self, conf: SystemctlConf) -> bool:
        status_file = self.get_status_file_from(conf)
        pid_file = self.pid_file_from(conf)
        return self.getsize(status_file) > 0 or self.getsize(pid_file) > 0
    def is_running_unit(self, unit: str) -> bool:
        conf = self.unitfiles.get_conf(unit)
        return self.is_running_unit_from(conf)
    def pidlist_of(self, pid: Optional[int]) -> List[int]:
        if not pid:
            return []
        pidlist = [pid]
        pids = [pid]
        for depth in range(PROC_MAX_DEPTH):
            for pid_entry in os.listdir(_proc_pid_dir):
                pid = to_intN(pid_entry)
                if pid is None:
                    continue
                proc_status = _proc_pid_status.format(**locals())
                if os.path.isfile(proc_status):
                    try:
                        with open(proc_status) as f:
                            for line in f:
                                if line.startswith("PPid:"):
                                    ppid_text = line[len("PPid:"):].strip()
                                    try: ppid = int(ppid_text)
                                    except ValueError: continue
                                    if ppid in pidlist and pid not in pids:
                                        pids += [pid]
                    except IOError as e:
                        logg.warning("%s >> %s", proc_status, e)
                        continue
            if len(pids) != len(pidlist):
                pidlist = pids[:]
                continue
        return pids
    def echo(self, *targets: str) -> str:
        line = " ".join(*targets)
        logg.info(" == echo == %s", line)
        return line
    def killall(self, *targets: str) -> bool:
        mapping: Dict[str, signal.Signals] = {}
        mapping[":3"] = signal.SIGQUIT
        mapping[":QUIT"] = signal.SIGQUIT
        mapping[":6"] = signal.SIGABRT
        mapping[":ABRT"] = signal.SIGABRT
        mapping[":9"] = signal.SIGKILL
        mapping[":KILL"] = signal.SIGKILL
        sig: signal.Signals = signal.SIGTERM
        for target in targets:
            if target.startswith(":"):
                if target in mapping:
                    sig = mapping[target]
                else: # pragma: no cover
                    logg.error("unsupported %s", target)
                continue
            for pid_entry in os.listdir(_proc_pid_dir):
                pid = to_intN(pid_entry)
                if pid:
                    try:
                        cmdline = _proc_pid_cmdline.format(**locals())
                        with open(cmdline) as f:
                            cmd = f.read().split("\0")
                        logg.log(DEBUG_KILLALL, "cmdline %s", cmd)
                        found = None
                        cmd_exe = os.path.basename(cmd[0])
                        logg.log(DEBUG_KILLALL, "cmd.exe '%s'", cmd_exe)
                        if fnmatch.fnmatchcase(cmd_exe, target):
                            found = "exe"
                        if len(cmd) > 1 and cmd_exe.startswith("python"):
                            nonoption = 1 # atleast skip over '-u' unbuffered
                            while nonoption < len(cmd) and cmd[nonoption].startswith("-"): nonoption += 1
                            cmd_arg = os.path.basename(cmd[nonoption])
                            logg.log(DEBUG_KILLALL, "cmd.arg '%s'", cmd_arg)
                            if fnmatch.fnmatchcase(cmd_arg, target):
                                found = "arg"
                            if cmd_exe.startswith("coverage") or cmd_arg.startswith("coverage"):
                                x = cmd.index("--")
                                if x > 0 and x+1 < len(cmd):
                                    cmd_run = os.path.basename(cmd[x+1])
                                    logg.log(DEBUG_KILLALL, "cmd.run '%s'", cmd_run)
                                    if fnmatch.fnmatchcase(cmd_run, target):
                                        found = "run"
                        if found:
                            logg.log(DEBUG_KILLALL, "%s found %s %s", found, pid, [c for c in cmd])
                            if pid != os.getpid():
                                logg.debug(" kill -%s %s # %s", sig, pid, target)
                                os.kill(pid, sig)
                    except Exception as e:  # pylint: disable=broad-exception-caught
                        logg.error("kill -%s %s >> %s", sig, pid, e)
        return True
    def force_ipv4(self) -> None:
        """ only ipv4 localhost in /etc/hosts """
        logg.debug("checking hosts sysconf for '::1 localhost'")
        lines: List[str] = []
        sysconf_hosts = os_path(self._root, _etc_hosts)
        with open(sysconf_hosts) as f:
            for line in f:
                if "::1" in line:
                    newline = re.sub("\\slocalhost\\s", " ", line)
                    if line != newline:
                        logg.info("%s: '%s' => '%s'", _etc_hosts, line.rstrip(), newline.rstrip())
                        line = newline
                lines.append(line)
        with open(sysconf_hosts, "w") as f:
            for line in lines:
                f.write(line)
    def force_ipv6(self) -> None:
        """ only ipv4 localhost in /etc/hosts """
        logg.debug("checking hosts sysconf for '127.0.0.1 localhost'")
        lines: List[str] = []
        sysconf_hosts = os_path(self._root, _etc_hosts)
        with open(sysconf_hosts) as f:
            for line in f:
                if "127.0.0.1" in line:
                    newline = re.sub("\\slocalhost\\s", " ", line)
                    if line != newline:
                        logg.info("%s: '%s' => '%s'", _etc_hosts, line.rstrip(), newline.rstrip())
                        line = newline
                lines.append(line)
        with open(sysconf_hosts, "w") as f:
            for line in lines:
                f.write(line)
    def help_list(self, show_all: Optional[int] = None) -> Dict[str, str]:
        show_all = self._show_all if show_all is None else show_all
        help_docs: Dict[str, str] = {}
        for name in dir(self):
            method = getattr(self, name)
            doctext = getattr(method, "__doc__")
            if not doctext:
                continue
            if " -- " in doctext or " --- " in doctext:
                firstword = doctext.strip().split(" ", 1)[0]
                help_docs[firstword] = doctext
            elif show_all and not name.startswith("_") and callable(method):
                internal = "__" + name
                help_docs[internal] = internal + " = " + doctext
        return help_docs
    def help_modules(self, *args: str) -> List[str]:
        """help [command] -- show this help
        """
        lines: List[str] = []
        okay = True
        prog = os.path.basename(sys.argv[0])
        if not args:
            help_docs = self.help_list()
            lines.append("%s command [options]..." % prog)
            lines.append("")
            lines.append("Commands:")
            for name in sorted(help_docs):
                doc = help_docs[name]
                firstline = doc.split("\n")[0]
                lines.append(" " + firstline.strip())
        else:
            help_docs = self.help_list(show_all = 1)
            for arg in args:
                if arg not in help_docs:
                    print("error: no such command '%s'" % arg)
                    okay = False
                else:
                    doc = help_docs[arg]
                    doc_text = doc.replace("\n", "\n\n", 1).strip()
                    lines.append("%s %s" % (prog, doc_text))
        if not okay:
            self.help_modules()
            self.error |= NOT_OK
            return []
        return lines
    def systemd_version(self) -> str:
        """ the version line for systemd compatibility """
        return "systemd %s\n  - via systemctl.py %s" % (self._systemd_version, __version__)
    def systemd_features(self) -> str:
        """ the info line for systemd features """
        features1 = "-PAM -AUDIT -SELINUX -IMA -APPARMOR -SMACK"
        features2 = " +SYSVINIT -UTMP -LIBCRYPTSETUP -GCRYPT -GNUTLS"
        features3 = " -ACL -XZ -LZ4 -SECCOMP -BLKID -ELFUTILS -KMOD -IDN"
        return features1+features2+features3
    def version_info(self) -> List[str]:
        """ version -- show systemd version details and features """
        return [self.systemd_version(), self.systemd_features()]
    def test_float(self) -> float:
        """ return 'Unknown result type' """
        return 0. # "Unknown result type"

def print_begin(argv: List[str], args: List[str]) -> None:
    script = os.path.realpath(argv[0])
    system = _user_mode and " --user" or " --system"
    init = INIT_MODE and " --init" or 0
    logg.info("EXEC BEGIN %s %s%s(%s)", script, " ".join(args), system, init)
    if _root and not is_good_root(_root):
        logg.warning("begin: the --root=x should have atleast three levels /tmp/test_123/root")
        logg.warning("begin: but --root=%s ", _root)

def print_begin2(args: List[str]) -> None:
    logg.debug("======= systemctl.py %s", " ".join(args))

def is_not_ok(result: bool) -> int:
    logg.log(DEBUG_RESULT, "EXEC END %s", result)
    if result is False:
        return NOT_OK
    return 0

def print_str(result: Optional[str]) -> None:
    if result is None:
        logg.log(TRACE_RESULT, "     END %s", result)
        return
    print(result)
    result1 = result.split("\n")[0][:-20]
    logg.log(DEBUG_RESULT, "EXEC END '%s...'", result1)
    logg.log(TRACE_RESULT, "     END '%s'", result)
def print_str_list(result: Union[None, List[str]]) -> None:
    if result is None:
        logg.log(TRACE_RESULT, "    END %s", result)
        return
    shown = 0
    for element in result:
        print(element)
        shown += 1
    logg.log(DEBUG_RESULT, "EXEC END %i items", shown)
    logg.log(TRACE_RESULT, "     END %s", result)
def print_str_list_list(result: Union[List[Tuple[str]], List[Tuple[str, str]], List[Tuple[str, str, str]]]) -> None:
    shown = 0
    for element in result:
        print("\t".join([str(elem) for elem in element]))
        shown += 1
    logg.log(DEBUG_RESULT, "EXEC END %i items", shown)
    logg.log(TRACE_RESULT, "     END %s", result)
def print_str_dict(result: Union[None, Dict[str, str]]) -> None:
    if result is None:
        logg.log(TRACE_RESULT, "     END %s", result)
        return
    shown = 0
    for key in sorted(result.keys()):
        element = result[key]
        print("%s=%s" % (key, element))
        shown += 1
    logg.log(DEBUG_RESULT, "EXEC END %i items", shown)
    logg.log(TRACE_RESULT, "     END %s", result)

def runcommand(command: str, *modules: str) -> int:
    systemctl = Systemctl()
    if FORCE_IPV4:
        systemctl.force_ipv4()
    elif FORCE_IPV6:
        systemctl.force_ipv6()
    exitcode = 0
    if command in ["help"]:
        print_str_list(systemctl.help_modules(*modules))
    elif command in ["cat"]:
        print_str(systemctl.cat_modules(*modules))
    elif command in ["clean"]:
        exitcode = is_not_ok(systemctl.clean_modules(*modules))
    elif command in ["command"]:
        print_str_list(systemctl.command_of_unit(*modules))
    elif command in ["daemon-reload", "daemon-reexec"]:
        exitcode = is_not_ok(systemctl.daemon_reload_target())
    elif command in ["default"]:
        exitcode = is_not_ok(systemctl.default_system())
    elif command in ["default-services"]:
        print_str_list(systemctl.default_services_modules(*modules))
    elif command in ["disable"]:
        exitcode = is_not_ok(systemctl.disable_modules(*modules))
    elif command in ["enable"]:
        exitcode = is_not_ok(systemctl.enable_modules(*modules))
    elif command in ["environment"]:
        print_str_dict(systemctl.environment_of_unit(*modules))
    elif command in ["get-default"]:
        print_str(systemctl.get_default_target())
    elif command in ["get-preset"]:
        for module in modules:
            print_str(systemctl.unitfiles.get_preset_of_unit(module))
    elif command in ["get-fixed-preset"]:
        for module in modules:
            print_str(systemctl.unitfiles.get_fixed_preset_of_unit(module, show_all = _show_all, force = _force))
    elif command in ["halt"]:
        exitcode = is_not_ok(systemctl.halt_target())
    elif command in ["init"]:
        exitcode = is_not_ok(systemctl.init_modules(*modules))
    elif command in ["is-active"]:
        print_str_list(systemctl.is_active_modules(*modules))
    elif command in ["is-enabled"]:
        print_str_list(systemctl.is_enabled_modules(*modules))
    elif command in ["is-failed"]:
        print_str_list(systemctl.is_failed_modules(*modules))
    elif command in ["is-system-running"]:
        print_str(systemctl.is_system_running_info())
    elif command in ["kill"]:
        exitcode = is_not_ok(systemctl.kill_modules(*modules))
    elif command in ["list-start-dependencies"]:
        print_str_list_list(systemctl.list_start_dependencies_modules(*modules))
    elif command in ["list-dependencies"]:
        print_str_list(systemctl.list_dependencies_modules(*modules))
    elif command in ["list-unit-files"]:
        print_str_list_list(systemctl.list_unit_files_modules(*modules))
    elif command in ["list-units"]:
        print_str_list_list(systemctl.list_units_modules(*modules))
    elif command in ["listen"]:
        exitcode = is_not_ok(systemctl.listen_modules(*modules))
    elif command in ["log", "logs"]:
        exitcode = is_not_ok(systemctl.log_modules(*modules))
    elif command in ["mask"]:
        exitcode = is_not_ok(systemctl.mask_modules(*modules))
    elif command in ["preset"]:
        exitcode = is_not_ok(systemctl.preset_modules(*modules))
    elif command in ["preset-all"]:
        exitcode = is_not_ok(systemctl.preset_all_modules())
    elif command in ["reap-zombies"]:
        print_str(systemctl.reap_zombies_target())
    elif command in ["reload"]:
        exitcode = is_not_ok(systemctl.reload_modules(*modules))
    elif command in ["reload-or-restart"]:
        exitcode = is_not_ok(systemctl.reload_or_restart_modules(*modules))
    elif command in ["reload-or-try-restart"]:
        exitcode = is_not_ok(systemctl.reload_or_try_restart_modules(*modules))
    elif command in ["reset-failed"]:
        exitcode = is_not_ok(systemctl.reset_failed_modules(*modules))
    elif command in ["restart"]:
        exitcode = is_not_ok(systemctl.restart_modules(*modules))
    elif command in ["set-default"]:
        print_str(systemctl.set_default_modules(*modules))
    elif command in ["show"]:
        print_str_list(systemctl.show_modules(*modules))
    elif command in ["show-environment"]:
        print_str_list(systemctl.system_exec_env())
    elif command in ["start"]:
        exitcode = is_not_ok(systemctl.start_modules(*modules))
    elif command in ["status"]:
        print_str(systemctl.status_modules(*modules))
    elif command in ["stop"]:
        exitcode = is_not_ok(systemctl.stop_modules(*modules))
    elif command in ["try-restart"]:
        exitcode = is_not_ok(systemctl.try_restart_modules(*modules))
    elif command in ["unmask"]:
        exitcode = is_not_ok(systemctl.unmask_modules(*modules))
    elif command in ["version"]:
        print_str_list(systemctl.version_info())
    elif command in ["__cat_unit"]:
        print_str(systemctl.cat_unit(*modules))
    elif command in ["__get_active_unit"]:
        print_str(systemctl.get_active_unit(*modules))
    elif command in ["__get_description"]:
        print_str(systemctl.unitfiles.get_description(*modules))
    elif command in ["__get_status_file"]:
        print_str(systemctl.get_status_file(modules[0]))
    elif command in ["__get_status_pid_file", "__get_pid_file"]:
        print_str(systemctl.get_status_pid_file(modules[0]))
    elif command in ["__disable_unit"]:
        exitcode = is_not_ok(systemctl.disable_unit(*modules))
    elif command in ["__enable_unit"]:
        exitcode = is_not_ok(systemctl.enable_unit(*modules))
    elif command in ["__is_enabled"]:
        exitcode = is_not_ok(systemctl.is_enabled(*modules))
    elif command in ["__killall"]:
        exitcode = is_not_ok(systemctl.killall(*modules))
    elif command in ["__kill_unit"]:
        exitcode = is_not_ok(systemctl.kill_unit(*modules))
    elif command in ["__load_preset_files"]:
        print_str_list(systemctl.unitfiles.load_preset_files(*modules))
    elif command in ["__mask_unit"]:
        exitcode = is_not_ok(systemctl.mask_unit(*modules))
    elif command in ["__read_env_file"]:
        print_str_list_list(list(systemctl.unitfiles.read_env_file(*modules)))
    elif command in ["__reload_unit"]:
        exitcode = is_not_ok(systemctl.reload_unit(*modules))
    elif command in ["__reload_or_restart_unit"]:
        exitcode = is_not_ok(systemctl.reload_or_restart_unit(*modules))
    elif command in ["__reload_or_try_restart_unit"]:
        exitcode = is_not_ok(systemctl.reload_or_try_restart_unit(*modules))
    elif command in ["__reset_failed_unit"]:
        exitcode = is_not_ok(systemctl.reset_failed_unit(*modules))
    elif command in ["__restart_unit"]:
        exitcode = is_not_ok(systemctl.restart_unit(*modules))
    elif command in ["__start_unit"]:
        exitcode = is_not_ok(systemctl.start_unit(*modules))
    elif command in ["__stop_unit"]:
        exitcode = is_not_ok(systemctl.stop_unit(*modules))
    elif command in ["__try_restart_unit"]:
        exitcode = is_not_ok(systemctl.try_restart_unit(*modules))
    elif command in ["__test_start_unit"]:
        systemctl.test_start_unit(*modules)
    elif command in ["__unmask_unit"]:
        exitcode = is_not_ok(systemctl.unmask_unit(*modules))
    elif command in ["__show_unit_items"]:
        print_str_list_list(list(systemctl.show_unit_items(*modules)))
    else:
        logg.error("Unknown operation %s", command)
        return EXIT_FAILURE
    #
    exitcode |= systemctl.error
    return exitcode

def main() -> int:
    # pylint: disable=global-statement
    global _extra_vars, _force, _full, _log_lines, _no_pager, _no_reload, _no_legend, _no_ask_password
    global _now, _preset_mode, _quiet, _root, _show_all, _show_value, _only_state, _only_type, _only_property, _only_what
    global DefaultMaximumTimeout, INIT_MODE, EXIT_MODE, _user_mode, FORCE_IPV4, FORCE_IPV6
    import optparse # pylint: disable=deprecated-module # not anymore
    _o = optparse.OptionParser("%prog [options] command [name...]", description=__doc__.strip(),
                               epilog="use 'help' command for more information")
    _o.add_option("--version", action="store_true",
                  help="Show package version")
    _o.add_option("--system", action="store_true", default=False,
                  help="Connect to system manager (default)") # overrides --user
    _o.add_option("--user", action="store_true", default=_user_mode,
                  help="Connect to user service manager")
    # _o.add_option("-H", "--host", metavar="[USER@]HOST",
    #     help="Operate on remote host*")
    # _o.add_option("-M", "--machine", metavar="CONTAINER",
    #     help="Operate on local container*")
    _o.add_option("-t", "--type", metavar="TYPE", action="append", dest="only_type", default=_only_type,
                  help="List units of a particual type")
    _o.add_option("--state", metavar="STATE", action="append", dest="only_state", default=_only_state,
                  help="List units with particular LOAD or SUB or ACTIVE state")
    _o.add_option("--failed", action="append_const", const="failed", dest="only_state",
                  help="Same as --state=failed")
    _o.add_option("-p", "--property", metavar="NAME", action="append", dest="only_property", default=_only_property,
                  help="Show only properties by this name")
    _o.add_option("--value", action="store_true", dest="show_value", default=_show_value,
                  help="When showing properties, only print the value")
    _o.add_option("--what", metavar="TYPE", action="append", dest="only_what", default=_only_what,
                  help="Defines the service directories to be cleaned (configuration, state, cache, logs, runtime)")
    _o.add_option("-a", "--all", action="count", dest="show_all", default=_show_all,
                  help="Show all loaded units/properties, including dead empty ones. To list all units installed on the system, use the 'list-unit-files' command instead")
    _o.add_option("-l", "--full", action="store_true", default=_full,
                  help="Don't ellipsize unit names on output (never ellipsized)")
    _o.add_option("--reverse", action="store_true",
                  help="Show reverse dependencies with 'list-dependencies' (ignored)")
    _o.add_option("--job-mode", metavar="MODE",
                  help="Specify how to deal with already queued jobs, when queuing a new job (ignored)")
    _o.add_option("--show-types", action="store_true",
                  help="When showing sockets, explicitly show their type (ignored)")
    _o.add_option("-i", "--ignore-inhibitors", action="store_true",
                  help="When shutting down or sleeping, ignore inhibitors (ignored)")
    _o.add_option("--kill-who", metavar="WHO",
                  help="Who to send signal to (ignored)")
    _o.add_option("-s", "--signal", metavar="SIG",
                  help="Which signal to send (ignored)")
    _o.add_option("--now", action="count", default=_now,
                  help="Start or stop unit in addition to enabling or disabling it")
    _o.add_option("-q", "--quiet", action="store_true", default=_quiet,
                  help="Suppress output")
    _o.add_option("--no-block", action="store_true", default=False,
                  help="Do not wait until operation finished (ignored)")
    _o.add_option("--no-legend", action="store_true", default=_no_legend,
                  help="Do not print a legend (column headers and hints)")
    _o.add_option("--no-wall", action="store_true", default=False,
                  help="Don't send wall message before halt/power-off/reboot (ignored)")
    _o.add_option("--no-reload", action="store_true", default=_no_reload,
                  help="Don't reload daemon after en-/dis-abling unit files")
    _o.add_option("--no-ask-password", action="store_true", default=_no_ask_password,
                  help="Do not ask for system passwords")
    # _o.add_option("--global", action="store_true", dest="globally", default=_globally,
    #    help="Enable/disable unit files globally") # for all user logins
    # _o.add_option("--runtime", action="store_true",
    #     help="Enable unit files only temporarily until next reboot")
    _o.add_option("-f", "--force", action="store_true", default=_force,
                  help="When enabling unit files, override existing symblinks / When shutting down, execute action immediately")
    _o.add_option("--preset-mode", metavar="TYPE", default=_preset_mode,
                  help="Apply only enable, only disable, or all presets [%default]")
    _o.add_option("--root", metavar="PATH", default=_root,
                  help="Enable unit files in the specified root directory (used for alternative root prefix)")
    _o.add_option("-n", "--lines", metavar="NUM",
                  help="Number of journal entries to show")
    _o.add_option("-o", "--output", metavar="CAT",
                  help="change journal output mode [short, ..., cat] (ignored)")
    _o.add_option("--plain", action="store_true",
                  help="Print unit dependencies as a list instead of a tree (ignored)")
    _o.add_option("--marked", action="store_true", default=False,
                  help="Restart/reload previously marked units finished (ignored)")
    _o.add_option("--no-pager", action="store_true", default=_no_pager,
                  help="Do not pipe output into pager (mostly ignored)")
    _o.add_option("--no-warn", action="store_true",
                  help="Do not generate certain warnings (ignored)")
    #
    _o.add_option("--maxtimeout", metavar="SEC", default=DefaultMaximumTimeout,
                  help="..override max timeout [%default]")
    _o.add_option("-c", "--config", metavar="NAME=VAL", action="append", default=[],
                  help="..override internal variables (InitLoopSleep,SysInitTarget) {%default}")
    _o.add_option("-e", "--extra-vars", "--environment", metavar="NAME=VAL", action="append", default=[],
                  help="..override settings in the syntax of 'Environment='")
    _o.add_option("-v", "--verbose", action="count", default=0,
                  help="..increase debugging information level")
    _o.add_option("-4", "--ipv4", action="store_true", default=FORCE_IPV4,
                  help="..only keep ipv4 localhost in /etc/hosts")
    _o.add_option("-6", "--ipv6", action="store_true", default=FORCE_IPV6,
                  help="..only keep ipv6 localhost in /etc/hosts")
    _o.add_option("-0", "--exit", action="count", default=0,
                  help="..exit init-process when no procs left (or -00 no services (start --now))")
    _o.add_option("-1", "--init", action="count", default=0,
                  help="..keep running as init-process (default if PID 1)")
    opt, args = _o.parse_args()
    logging.basicConfig(level = max(0, logging.FATAL - 10 * opt.verbose))
    logg.setLevel(max(0, NOTE - 5 * opt.verbose))
    #
    _extra_vars = opt.extra_vars
    _force = opt.force
    _full = opt.full
    _log_lines = opt.lines
    _no_pager = opt.no_pager
    _no_reload = opt.no_reload
    _no_legend = opt.no_legend
    _no_ask_password = opt.no_ask_password
    _now = int(opt.now)
    _preset_mode = opt.preset_mode
    _quiet = opt.quiet
    _root = opt.root
    _show_all = int(opt.show_all)
    _show_value = opt.show_value
    _only_state = opt.only_state
    _only_type = opt.only_type
    _only_property = opt.only_property
    _only_what = opt.only_what
    DefaultMaximumTimeout = to_int(opt.maxtimeout)
    FORCE_IPV4 = opt.ipv4
    FORCE_IPV6 = opt.ipv6
    # being PID 1 (or 0) in a container will imply --init
    pid1 = os.getpid()
    INIT_MODE = int(opt.init) or [1, 0].count(pid1)
    EXIT_MODE = int(opt.exit)
    _user_mode = opt.user
    if opt.system:
        _user_mode = False # override --user
    elif os.geteuid() and [1, 0].count(pid1):
        _user_mode = True
    #
    for setting in opt.config:
        nam, val = setting, "1"
        if "=" in setting:
            nam, val = setting.split("=", 1)
        elif nam.startswith("no-") or nam.startswith("NO-"):
            nam, val = nam[3:], "0"
        elif nam.startswith("No") or nam.startswith("NO"):
            nam, val = nam[2:], "0"
        if nam in globals():
            old = globals()[nam]
            if old is False or old is True:
                logg.debug("yes %s=%s", nam, val)
                globals()[nam] = (val in ("true", "True", "TRUE", "yes", "y", "Y", "YES", "1"))
                logg.debug("... _no_pager=%s", _no_pager)
            elif isinstance(old, float):
                logg.debug("num %s=%s", nam, val)
                globals()[nam] = float(val)
                logg.debug("... MinimumYield=%s", MinimumYield)
            elif isinstance(old, int):
                logg.debug("int %s=%s", nam, val)
                intvalues = {"NO": 0, "no": 0, "FALSE": 0, "false": 0, "TRUE": 1, "true": 1, "YES": 1, "yes": 1}
                intvalues.update({"TRACE": TRACE, "DEBUG": logging.DEBUG, "HINT": HINT, "INFO": logging.INFO, "NOTE": NOTE})
                if val in intvalues:
                    globals()[nam] = intvalues[val]
                else:
                    globals()[nam] = int(val)
                logg.debug("... InitLoopSleep=%s", InitLoopSleep)
            elif isinstance(old, str):
                logg.debug("str %s=%s", nam, val)
                globals()[nam] = val.strip()
                logg.debug("... SysInitTarget=%s", SysInitTarget)
            elif isinstance(old, list):
                logg.debug("str %s+=[%s]", nam, val)
                globals()[nam] += val.strip().split(",")
                logg.debug("... _extra_vars=%s", _extra_vars)
            else:
                logg.warning("(ignored) unknown target type -c '%s' : %s", nam, type(old))
        else:
            logg.warning("(ignored) unknown target config -c '%s' : no such variable", nam)
    #
    systemctl_debug_log = os_path(_root, expand_path(SYSTEMCTL_DEBUG_LOG, not _user_mode))
    systemctl_extra_log = os_path(_root, expand_path(SYSTEMCTL_EXTRA_LOG, not _user_mode))
    if os.access(systemctl_extra_log, os.W_OK):
        loggfile = logging.FileHandler(systemctl_extra_log)
        loggfile.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logg.addHandler(loggfile)
        logg.setLevel(max(0, logging.INFO - 10 * opt.verbose))
    if os.access(systemctl_debug_log, os.W_OK):
        loggfile = logging.FileHandler(systemctl_debug_log)
        loggfile.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logg.addHandler(loggfile)
        logg.setLevel(logging.DEBUG)
    #
    print_begin(sys.argv, args)
    #
    if opt.version:
        args = ["version"]
    if not args:
        if INIT_MODE:
            args = ["default"]
        else:
            args = ["list-units"]
    print_begin2(args)
    command = args[0]
    modules = args[1:]
    try:
        modules.remove("service")
    except ValueError:
        pass
    return runcommand(command, *modules)

if __name__ == "__main__":
    sys.exit(main())
