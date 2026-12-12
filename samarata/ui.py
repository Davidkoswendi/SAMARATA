"""Input kata sandi dengan tampilan bintang (*)."""
import sys
from getpass import getpass


def baca_sandi(prompt: str = "Kata sandi: ") -> str:
    """Membaca kata sandi dan menampilkan * untuk setiap karakter.
    Jika terminal tidak mendukung, otomatis memakai getpass biasa."""
    if not sys.stdin.isatty():
        return getpass(prompt)
    try:
        if sys.platform == "win32":
            return _sandi_windows(prompt)
        return _sandi_unix(prompt)
    except (ImportError, OSError):
        return getpass(prompt)


def _sandi_windows(prompt: str) -> str:
    """Fungsi internal untuk mendukung sandi windows."""
    import msvcrt

    sys.stdout.write(prompt)
    sys.stdout.flush()
    chars = []
    while True:
        ch = msvcrt.getwch()
        if ch in ("\r", "\n"):
            sys.stdout.write("\n")
            return "".join(chars)
        if ch == "\x03":  # Ctrl+C
            raise KeyboardInterrupt
        if ch in ("\x00", "\xe0"):  # tombol khusus (panah, dll.): abaikan
            msvcrt.getwch()
            continue
        if ch == "\b":  # Backspace
            if chars:
                chars.pop()
                sys.stdout.write("\b \b")
        else:
            chars.append(ch)
            sys.stdout.write("*")
        sys.stdout.flush()


def _sandi_unix(prompt: str) -> str:
    """Fungsi internal untuk mendukung sandi unix."""
    import termios
    import tty

    fd = sys.stdin.fileno()
    lama = termios.tcgetattr(fd)
    sys.stdout.write(prompt)
    sys.stdout.flush()
    chars = []
    try:
        tty.setraw(fd)
        while True:
            ch = sys.stdin.read(1)
            if ch in ("\r", "\n"):
                break
            if ch == "\x03":  # Ctrl+C
                raise KeyboardInterrupt
            if ch in ("\x7f", "\b"):  # Backspace
                if chars:
                    chars.pop()
                    sys.stdout.write("\b \b")
            elif ch == "\x1b":  # tombol khusus: abaikan
                continue
            else:
                chars.append(ch)
                sys.stdout.write("*")
            sys.stdout.flush()
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, lama)
    sys.stdout.write("\r\n")
    return "".join(chars)
