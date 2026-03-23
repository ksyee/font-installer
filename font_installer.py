#!/usr/bin/env python3
"""
Font Auto-Installer v1.0
Nerd Fonts & Pretendard 자동 설치 도구 (크로스 플랫폼)
지원 OS: Windows, macOS, Linux
"""

from __future__ import annotations

import os
import sys
import json
import shutil
import platform
import tempfile
import zipfile
import subprocess
import urllib.request
from pathlib import Path


# ─────────────────────────────────────────
#  터미널 색상
# ─────────────────────────────────────────
class C:
    _is_win = sys.platform == "win32"
    _has_ansi = not _is_win or os.environ.get("WT_SESSION") or os.environ.get("TERM")

    G  = "\033[92m"  if _has_ansi else ""   # Green
    B  = "\033[94m"  if _has_ansi else ""   # Blue
    Y  = "\033[93m"  if _has_ansi else ""   # Yellow
    R  = "\033[91m"  if _has_ansi else ""   # Red
    BD = "\033[1m"   if _has_ansi else ""   # Bold
    DIM= "\033[2m"   if _has_ansi else ""   # Dim
    RS = "\033[0m"   if _has_ansi else ""   # Reset


# ─────────────────────────────────────────
#  유틸리티
# ─────────────────────────────────────────
def hr(char="─", n=46):
    print(C.DIM + char * n + C.RS)

def ok(msg):  print(f"  {C.G}✔{C.RS} {msg}")
def warn(msg): print(f"  {C.Y}⚠{C.RS} {msg}")
def err(msg):  print(f"  {C.R}✗{C.RS} {msg}")
def info(msg): print(f"  {C.B}ℹ{C.RS} {msg}")


def download(url: str, dest: str, label: str = "다운로드"):
    """진행률 표시와 함께 파일 다운로드"""
    req = urllib.request.Request(url, headers={"User-Agent": "font-installer/1.0"})
    try:
        with urllib.request.urlopen(req) as resp:
            total = int(resp.headers.get("Content-Length", 0))
            size_mb = total / 1024 / 1024 if total else 0
            downloaded = 0
            block = 8192
            with open(dest, "wb") as f:
                while True:
                    chunk = resp.read(block)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total > 0:
                        pct = min(int(downloaded * 100 / total), 100)
                        filled = pct // 5
                        bar = "█" * filled + "░" * (20 - filled)
                        print(f"\r  {C.B}{label}{C.RS}: [{bar}] {pct:3d}%  ({size_mb:.1f} MB)", end="", flush=True)
    except Exception as e:
        print()
        raise RuntimeError(f"다운로드 실패: {e}\n  URL: {url}")
    print()


def get_github_latest(repo: str, fallback: str) -> str:
    """GitHub API로 최신 릴리즈 태그 조회"""
    try:
        url = f"https://api.github.com/repos/{repo}/releases/latest"
        req = urllib.request.Request(url, headers={"User-Agent": "font-installer/1.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            return json.loads(r.read())["tag_name"]
    except Exception:
        warn(f"버전 조회 실패 → 기본값 {fallback} 사용")
        return fallback


# ─────────────────────────────────────────
#  OS 감지 & 폰트 경로
# ─────────────────────────────────────────
def detect_os() -> str:
    s = platform.system()
    return {"Windows": "windows", "Darwin": "macos"}.get(s, "linux")


def font_dir(os_name: str) -> Path:
    if os_name == "windows":
        return Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    if os_name == "macos":
        return Path.home() / "Library" / "Fonts"
    return Path.home() / ".local" / "share" / "fonts"


# ─────────────────────────────────────────
#  폰트 파일 복사 & 등록
# ─────────────────────────────────────────
def copy_fonts(src: str, dest: Path, os_name: str) -> int:
    dest.mkdir(parents=True, exist_ok=True)
    count = 0
    skipped = 0

    for f in Path(src).rglob("*"):
        if f.suffix.lower() not in (".ttf", ".otf"):
            continue
        target = dest / f.name
        try:
            shutil.copy2(f, target)
        except OSError as e:
            if getattr(e, "winerror", None) == 1224:
                # 파일이 현재 사용 중 (이미 설치·로드됨) → 건너뜀
                skipped += 1
                continue
            raise
        if os_name == "windows":
            _register_windows_font(target)
        count += 1

    if skipped:
        warn(f"{skipped}개 파일은 이미 사용 중 → 건너뜀 (재시작 후 자동 적용)")

    return count


def _register_windows_font(font_path: Path):
    """Windows 레지스트리에 폰트 등록"""
    try:
        import winreg
        key_path = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, font_path.stem, 0, winreg.REG_SZ, str(font_path))
    except PermissionError:
        warn("레지스트리 등록 실패 (관리자 권한 필요) — 파일은 복사됨")
    except Exception:
        pass


def notify_windows():
    """Windows에 폰트 변경 알림 전송"""
    try:
        import ctypes
        ctypes.windll.user32.SendMessageW(0xFFFF, 0x001D, 0, 0)  # WM_FONTCHANGE broadcast
    except Exception:
        pass


def refresh_cache(os_name: str):
    if os_name == "linux":
        try:
            subprocess.run(["fc-cache", "-f"], capture_output=True)
            ok("fc-cache 갱신 완료")
        except FileNotFoundError:
            warn("fc-cache 없음 — 캐시 갱신 건너뜀")
    elif os_name == "windows":
        notify_windows()


# ─────────────────────────────────────────
#  Nerd Fonts 설치
# ─────────────────────────────────────────
NERD_FONTS_LIST = [
    ("D2Coding",       "D2Coding — NAVER, 한국어 개발자 필수"),
    ("JetBrainsMono",  "JetBrains Mono — IntelliJ 계열, 가장 인기"),
    ("FiraCode",       "Fira Code — 리게처(합자) 지원"),
    ("Hack",           "Hack — 터미널 최적화, 심플"),
    ("CascadiaCode",   "Cascadia Code — Windows Terminal 기본"),
    ("Meslo",          "Meslo LG — Powerlevel10k 추천"),
    ("SourceCodePro",  "Source Code Pro — Adobe, 가독성 우수"),
    ("UbuntuMono",     "Ubuntu Mono — Ubuntu 기본"),
    ("Inconsolata",    "Inconsolata — 좁은 자간, 클래식"),
    ("RobotoMono",     "Roboto Mono — Google, 균형 잡힌 디자인"),
    ("Mononoki",       "Mononoki — 작은 글씨에 강함"),
]


def select_nerd_fonts() -> list[str]:
    print(f"\n{C.BD}  Nerd Fonts 목록{C.RS}")
    hr()
    for i, (name, desc) in enumerate(NERD_FONTS_LIST, 1):
        print(f"  {C.Y}[{i:2d}]{C.RS} {C.BD}{name:<16}{C.RS} {C.DIM}{desc}{C.RS}")
    hr()
    print(f"  {C.Y}[ a]{C.RS} 전체 설치")
    print(f"  {C.Y}[ 0]{C.RS} 건너뛰기")

    raw = input(f"\n  {C.BD}선택{C.RS} (복수 입력 예: 1,3,5): ").strip()

    if raw == "0":
        return []
    if raw.lower() == "a":
        return [n for n, _ in NERD_FONTS_LIST]

    selected = []
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit():
            idx = int(part) - 1
            if 0 <= idx < len(NERD_FONTS_LIST):
                selected.append(NERD_FONTS_LIST[idx][0])
            else:
                warn(f"'{part}' 는 잘못된 번호 — 건너뜀")
    return selected


def install_nerd_font(name: str, dest: Path, os_name: str):
    version = get_github_latest("ryanoasis/nerd-fonts", "v3.2.1")
    url = f"https://github.com/ryanoasis/nerd-fonts/releases/download/{version}/{name}.zip"

    with tempfile.TemporaryDirectory() as tmp:
        zip_path = os.path.join(tmp, f"{name}.zip")
        ext_path = os.path.join(tmp, "extracted")

        download(url, zip_path, f"{name} NF")

        print(f"  압축 해제 중...", end="", flush=True)
        with zipfile.ZipFile(zip_path) as zf:
            zf.extractall(ext_path)
        print(f"\r  압축 해제 완료          ")

        count = copy_fonts(ext_path, dest, os_name)
        ok(f"{name} Nerd Font — {count}개 파일 설치")


# ─────────────────────────────────────────
#  Pretendard 설치
# ─────────────────────────────────────────
PRETENDARD_VARIANTS = [
    ("full",   "Pretendard (전체판)",          "Pretendard-{ver}.zip"),
    ("jp",     "Pretendard JP (일본어 포함)",   "PretendardJP-{ver}.zip"),
    ("std",    "Pretendard Std (경량판)",       "PretendardStd-{ver}.zip"),
    ("gov",    "Pretendard GOV (공공서체)",      "PretendardGOV-{ver}.zip"),
]


def select_pretendard_variant() -> tuple[str, str] | None:
    print(f"\n  {C.BD}Pretendard 버전 선택{C.RS}")
    hr()
    for i, (_, label, _) in enumerate(PRETENDARD_VARIANTS, 1):
        print(f"  {C.Y}[{i}]{C.RS} {label}")
    print(f"  {C.Y}[0]{C.RS} 건너뛰기")

    raw = input(f"\n  선택: ").strip()
    if raw == "0" or not raw.isdigit():
        return None
    idx = int(raw) - 1
    if 0 <= idx < len(PRETENDARD_VARIANTS):
        return PRETENDARD_VARIANTS[idx][0], PRETENDARD_VARIANTS[idx][2]
    return None


def install_pretendard(dest: Path, os_name: str):
    result = select_pretendard_variant()
    if result is None:
        info("Pretendard 설치 건너뜀")
        return

    _, zip_tpl = result
    version = get_github_latest("orioncactus/pretendard", "v1.3.9")
    ver_num = version.lstrip("v")
    zip_name = zip_tpl.replace("{ver}", ver_num)
    url = f"https://github.com/orioncactus/pretendard/releases/download/{version}/{zip_name}"

    with tempfile.TemporaryDirectory() as tmp:
        zip_path = os.path.join(tmp, zip_name)
        ext_path = os.path.join(tmp, "extracted")

        download(url, zip_path, "Pretendard")

        print("  압축 해제 중...", end="", flush=True)
        with zipfile.ZipFile(zip_path) as zf:
            # Pretendard zip 내 static/TTF 경로만 필터 추출
            names = [n for n in zf.namelist() if n.lower().endswith((".ttf", ".otf"))]
            for n in names:
                zf.extract(n, ext_path)
        print(f"\r  압축 해제 완료          ")

        count = copy_fonts(ext_path, dest, os_name)
        ok(f"Pretendard — {count}개 파일 설치")


# ─────────────────────────────────────────
#  메인
# ─────────────────────────────────────────
def print_banner():
    print(f"""
{C.B}{C.BD}╔══════════════════════════════════════════════╗
║        🔤  Font Auto-Installer  v1.0         ║
║     Nerd Fonts & Pretendard 자동 설치기      ║
╚══════════════════════════════════════════════╝{C.RS}
""")


def check_admin_windows():
    try:
        import ctypes
        if not ctypes.windll.shell32.IsUserAnAdmin():
            warn("관리자 권한 없음 — 사용자 폰트 디렉터리에 설치됩니다.")
            warn("시스템 전체 설치는 '관리자로 실행' 후 재실행하세요.")
    except Exception:
        pass


def main():
    print_banner()

    os_name = detect_os()
    fdir = font_dir(os_name)

    info(f"감지된 OS    : {platform.system()} {platform.release()}")
    info(f"폰트 설치 경로: {fdir}")

    if os_name == "windows":
        check_admin_windows()

    # ── 설치 메뉴
    print(f"\n{C.BD}  설치할 폰트 선택{C.RS}")
    hr()
    print(f"  {C.Y}[1]{C.RS} Nerd Fonts 만")
    print(f"  {C.Y}[2]{C.RS} Pretendard 만")
    print(f"  {C.Y}[3]{C.RS} Nerd Fonts + Pretendard (모두)")
    print(f"  {C.Y}[0]{C.RS} 종료")
    hr()

    choice = input(f"  {C.BD}선택{C.RS}: ").strip()

    if choice == "0":
        print("  종료합니다.")
        return

    do_nerd       = choice in ("1", "3")
    do_pretendard = choice in ("2", "3")

    nerd_fonts = []
    if do_nerd:
        nerd_fonts = select_nerd_fonts()

    # ── 설치 시작
    print(f"\n{C.BD}  ── 설치 시작 ──{C.RS}")
    hr("═")

    errors = []

    for name in nerd_fonts:
        print(f"\n  {C.BD}[Nerd Font]{C.RS} {name}")
        try:
            install_nerd_font(name, fdir, os_name)
        except Exception as e:
            err(str(e))
            errors.append(f"Nerd Font/{name}: {e}")

    if do_pretendard:
        print(f"\n  {C.BD}[Pretendard]{C.RS}")
        try:
            install_pretendard(fdir, os_name)
        except Exception as e:
            err(str(e))
            errors.append(f"Pretendard: {e}")

    # ── 캐시 갱신
    print()
    refresh_cache(os_name)

    # ── 결과 요약
    hr("═")
    if errors:
        print(f"\n  {C.Y}{C.BD}⚠ 일부 오류 발생:{C.RS}")
        for e in errors:
            err(e)
    else:
        print(f"\n  {C.G}{C.BD}✅ 모든 폰트 설치 완료!{C.RS}")

    if os_name == "windows":
        print(f"\n  {C.Y}💡 터미널/에디터를 재시작해야 폰트가 반영됩니다.{C.RS}")
    elif os_name == "macos":
        print(f"\n  {C.Y}💡 Font Book에서 설치 여부를 확인할 수 있습니다.{C.RS}")

    print()
    if os_name == "windows":
        input("  Enter를 눌러 종료...")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n\n  {C.Y}사용자가 취소했습니다.{C.RS}")
        sys.exit(0)
