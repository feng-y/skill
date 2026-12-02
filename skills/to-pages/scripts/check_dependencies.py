#!/usr/bin/env python3
"""Read-only dependency probe for the selected to-pages capabilities."""
import argparse
import json
from pathlib import Path
import sys

REQUIREMENTS = Path(__file__).resolve().with_name("requirements-render.txt")


def check(*, markdown=False, browser=False, chromium=None, launch=True):
    missing = []
    commands = []
    if markdown:
        from render_markdown import dependencies
        try:
            dependencies()
        except ValueError:
            missing.append("markdown_render_dependencies")
            commands.append([sys.executable, "-m", "pip", "install", "-r", str(REQUIREMENTS)])
    if browser:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            missing.append("playwright")
            commands.append([sys.executable, "-m", "pip", "install", "playwright"])
            if chromium is None:
                commands.append([sys.executable, "-m", "playwright", "install", "chromium"])
        else:
            try:
                with sync_playwright() as p:
                    executable = Path(chromium or p.chromium.executable_path)
                    if not executable.is_file():
                        missing.append("chromium")
                        if chromium is None:
                            commands.append([sys.executable, "-m", "playwright", "install", "chromium"])
                    elif launch:
                        # Standalone readiness probe can still launch the browser.
                        # This catches missing shared libraries, not just missing files.
                        browser_instance = p.chromium.launch(timeout=5000, **(
                            {"executable_path": chromium} if chromium else {}))
                        browser_instance.close()
            except Exception:
                missing.append("chromium_launch_failed")
                # A missing OS library is only one possible cause. Do not
                # prescribe privileged installation without inspecting it.
    next_action = ("request_install_approval" if commands else
                   "diagnose_dependency_failure" if missing else "continue")
    affected = []
    if "markdown_render_dependencies" in missing:
        affected.append("markdown_rendering")
    if any(item in missing for item in ("playwright", "chromium", "chromium_launch_failed")):
        affected.append("full_browser_visual_verification")
    result = {"status": "dependencies_missing" if missing else "ready",
              "missing": missing, "install_commands": commands,
              "requires_user_approval": bool(commands),
              "next_action": next_action, "affected_capabilities": affected,
              "browser_probe": "launch" if browser and launch else "installation_only" if browser else "not_required"}
    if commands:
        result["approval_prompt"] = (
            "缺少 " + ", ".join(missing) + "；安装缺失依赖并复查后可完成 "
            + ", ".join(affected) + "。是否同意执行 install_commands？")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--markdown", action="store_true")
    parser.add_argument("--browser", action="store_true")
    parser.add_argument("--chromium")
    parser.add_argument("--no-launch",action="store_true",help="Check browser installation only; actual launch is deferred to browser verification")
    args = parser.parse_args()
    if not (args.markdown or args.browser):
        parser.error("select --markdown and/or --browser")
    if (args.chromium or args.no_launch) and not args.browser:
        parser.error("--chromium and --no-launch require --browser")
    result = check(markdown=args.markdown, browser=args.browser, chromium=args.chromium, launch=not args.no_launch)
    print(json.dumps(result, ensure_ascii=False))
    return 2 if result["missing"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
