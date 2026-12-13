"""The tts console command. Only talks to the signed-in user's running local engine."""

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

import httpx
import psutil

# Managed launchers run Python in isolated mode. Import only sibling app modules.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from audio_files import FORMATS, LEVELS, AudioSettings, convert_file

ROOT = Path(os.getenv("TTS_HOME", Path.home() / ".tts-studio"))


class Parser(argparse.ArgumentParser):
    def error(self, message):
        if "--json" in sys.argv[1:]:
            self.exit(2, json.dumps({"error": message}) + "\n")
        super().error(message)


def parser():
    p = Parser(
        prog="tts",
        description="TTS Studio · local voices and audio exports",
        allow_abbrev=False,
    )
    p.add_argument("--json", action="store_true", help="machine-readable output")
    commands = p.add_subparsers(dest="command", required=True)

    def cmd(name, description, *aliases):
        q = commands.add_parser(
            name,
            aliases=list(aliases),
            help=description,
            description=description,
            allow_abbrev=False,
        )
        q.set_defaults(command=name)
        q.add_argument(
            "--json",
            action="store_true",
            default=argparse.SUPPRESS,
            help="machine-readable output",
        )
        return q

    cmd("status", "Show engine and loaded model", "ps")
    cmd("list", "List catalog models and installation state", "ls").add_argument(
        "--installed", action="store_true"
    )
    for name, description, aliases in [
        ("show", "Show one model, voices and languages", ()),
        ("pull", "Install or resume a catalog model", ("install", "create", "resume")),
        ("update", "Refresh installed weights after unloading", ()),
        ("pause", "Pause a download", ()),
        ("cancel", "Discard a partial download", ()),
        ("rm", "Delete an unloaded model from disk", ("delete", "remove")),
        ("load", "Load an installed model into memory", ()),
    ]:
        q = cmd(name, description, *aliases)
        q.add_argument("model")
        if name == "pull":
            q.add_argument(
                "--no-wait",
                action="store_true",
                help="Start the download in the background",
            )
    cmd("unload", "Release a loaded model", "stop").add_argument("model", nargs="?")

    for name in ("run", "say", "convert", "config"):
        q = cmd(
            name,
            {
                "run": "Load MODEL and synthesize text",
                "say": "Speak to a file using the active model or Kokoro",
                "convert": "Convert a local audio file using FFmpeg",
                "config": "View or change the app's audio defaults",
            }[name],
        )
        if name in ("run", "say"):
            if name == "run":
                q.add_argument("model")
            else:
                q.add_argument("--model", "-m")
            q.add_argument(
                "text", nargs="?", help="Text, or read stdin if omitted or '-'"
            )
            q.add_argument("--voice", "-v", default="default")
            q.add_argument("--speed", type=float, default=1.0)
        if name == "convert":
            q.add_argument("input", type=Path)
        q.add_argument("--format", "-f", choices=FORMATS)
        q.add_argument("--compression", "-c", choices=LEVELS)
        if name == "config":
            q.add_argument("--ffmpeg", help="Absolute executable path, or 'auto'")
        else:
            q.add_argument(
                "--bitrate",
                type=int,
                help="Override audio target in kbps for lossy formats",
            )
            q.add_argument(
                "--output",
                "-o",
                type=Path,
                help="Destination filename. Extension selects the format.",
            )
            q.add_argument(
                "--force", action="store_true", help="Replace an existing output file"
            )
    return p


class Engine:
    def __init__(self, root):
        try:
            record = json.loads((root / "cli-session.json").read_text(encoding="utf-8"))
            if not psutil.pid_exists(int(record["pid"])):
                raise ValueError
            self.url = f"http://127.0.0.1:{int(record['port'])}/cli/"
            self.headers = {"Authorization": "Bearer " + record["token"]}
        except (OSError, KeyError, TypeError, ValueError) as exc:
            raise ValueError(
                "Open TTS Studio and wait for Local engine → Ready."
            ) from exc

    def call(self, route, **payload):
        try:
            response = httpx.request(
                "POST" if payload else "GET",
                self.url + route,
                headers=self.headers,
                json=payload or None,
                trust_env=False,
                timeout=httpx.Timeout(3600, connect=3),
            )
        except httpx.HTTPError as exc:
            raise ValueError(
                "Cannot reach the local engine. Check TTS Studio and retry."
            ) from exc
        if not response.is_success:
            if response.status_code == 401:
                raise ValueError("Session expired. Restart the command.")
            try:
                detail = response.json()["detail"]
            except (ValueError, KeyError):
                detail = None
            raise ValueError(
                detail
                if isinstance(detail, str)
                else "Invalid request or engine error. Check the model, text and audio settings."
            )
        return response.json()


def publish(source, dest, force):
    # Prepare on the destination volume, then commit without overwriting by default.
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        draft = Path(tmp) / dest.name
        shutil.copyfile(source, draft)
        if force:
            os.replace(draft, dest)
        else:
            os.link(draft, dest)


def audio(args, root):
    current = AudioSettings.read(root)
    if args.command == "config":
        if not (args.format or args.compression or args.ffmpeg is not None):
            return current.status()
        settings = current.override(args.format, args.compression)
        if args.ffmpeg is not None:
            settings.ffmpeg = (
                "" if args.ffmpeg == "auto" else str(Path(args.ffmpeg).expanduser())
            )
        return settings.save(root)

    dest = args.output.expanduser().absolute() if args.output else None
    ext = dest.suffix.lower().lstrip(".") if dest else ""
    if ext and (ext not in FORMATS or args.format and args.format != ext):
        raise ValueError("Choose a supported output extension matching --format.")
    settings = current.override(args.format or ext, args.compression)
    settings.codec(args.bitrate)
    if dest:
        if not ext:
            dest = dest.with_suffix("." + settings.format)
        if not dest.parent.is_dir():
            raise ValueError("Output directory does not exist.")
        if dest.exists() and not args.force:
            raise ValueError("Output exists. Choose another path or pass --force.")

    if args.command == "convert":
        return convert_file(
            settings,
            args.input.expanduser(),
            root / "exports",
            dest,
            args.force,
            args.bitrate,
        )
    text = args.text
    if text in (None, "-"):
        if sys.stdin.isatty():
            raise ValueError("Supply text or pipe it on stdin.")
        text = sys.stdin.read(50001)
    if not text.strip() or len(text) > 50000 or not 0.75 <= args.speed <= 2:
        raise ValueError("Use 1–50,000 characters and a speed from 0.75 to 2.")
    engine = Engine(root)
    model = args.model or engine.call("status")["active"] or "kokoro"
    result = engine.call(
        "render",
        model_id=model,
        text=text,
        voice=args.voice,
        speed=args.speed,
        format=settings.format,
        compression=settings.compression,
        bitrate=args.bitrate,
    )
    source = Path(result["path"])
    if (
        source.parent.resolve() != (root / "exports").resolve()
        or source.is_symlink()
        or not source.name.startswith("speech-")
    ):
        raise ValueError("Unexpected export path from the local engine.")
    if dest:
        publish(source, dest, args.force)
        source.unlink()
        result.update(path=str(dest), uri=dest.as_uri())
    return result


def run(args, root):
    op = args.command
    if op in ("config", "convert", "run", "say"):
        return audio(args, root)
    engine = Engine(root)
    status = engine.call("status")
    models = status.pop("models")
    if op == "status":
        return status
    if op == "list":
        return [m for m in models if not args.installed or m["state"] == "installed"]
    key = args.model or status["active"]
    model = next((m for m in models if m["id"] == key), None)
    if not model:
        raise ValueError(
            "Unknown model. Run 'tts list'." if key else "No active model."
        )
    if op == "show":
        return model
    if op in ("load", "unload", "update"):
        return engine.call(op, model_id=key)
    if op == "pull" and model["state"] == "installed":
        return model
    if op != "pull" or model["state"] != "downloading":
        action = {"pull": "download", "rm": "delete"}.get(op, op)
        state = engine.call("manage", model_id=key, action=action)
        model.update(state)
    if op == "pull" and not args.no_wait:
        last = None
        while model["state"] == "downloading":
            if not args.json and model.get("total"):
                percent = int(100 * model["done"] / model["total"])
                if percent != last:
                    print(f"{key} · {percent}%", file=sys.stderr)
                    last = percent
            time.sleep(0.75)
            model = next(m for m in engine.call("status")["models"] if m["id"] == key)
        if model["state"] != "installed":
            raise ValueError(model.get("error") or f"Download {model['state']}.")
    return model


def main():
    p = parser()
    args, rest = p.parse_known_args()
    # argparse stops matching optional positionals after an intervening flag.
    if rest:
        if (
            args.command == "run"
            and args.text is None
            and len(rest) == 1
            and not rest[0].startswith("-")
        ):
            args.text = rest[0]
        else:
            p.error("Unexpected arguments. See tts " + args.command + " --help.")
    try:
        result = run(args, ROOT)
        if args.json:
            print(json.dumps(result, ensure_ascii=False))
        elif isinstance(result, list):
            print(f"{'MODEL':16} {'STATE':14} {'SIZE':10} NAME")
            for m in result:
                print(
                    f"{m['id']:16} {m['state']:14} {m['bytes'] / 1e6:7.1f} MB {m['name']}"
                )
        elif "path" in result:
            print(result["path"])
        else:
            print(json.dumps(result, indent=2, ensure_ascii=False))
    except (OSError, ValueError) as exc:
        print(
            json.dumps({"error": str(exc)}) if args.json else f"tts: {exc}",
            file=sys.stderr,
        )
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
