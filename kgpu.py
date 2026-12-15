#!/usr/bin/env python3
"""kgpu - run a Jupyter server on a Kaggle GPU and connect VS Code to it.

  kgpu init                 optional: save settings (notebook name, ngrok domain, local token)
  kgpu up [options]         start a Kaggle GPU session and print the VS Code URL
  kgpu url                  print the current session's VS Code URL (copies it too)
  kgpu status               show Kaggle run status and whether Jupyter answers
  kgpu down                 shut the session down (stops GPU quota use)
"""
import argparse, json, os, re, secrets, shutil, subprocess, sys, tempfile, time
import urllib.request, urllib.error
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load_dotenv(path=HERE / ".env"):
    """Read KEY=value lines from .env into the environment (real env vars win)."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.removeprefix("export ").split("=", 1)
        k, v = k.strip(), v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
            v = v[1:-1]
        if k and v:
            os.environ.setdefault(k, v)


load_dotenv()
STATE_DIR = Path(os.environ.get("KGPU_HOME", Path.home() / ".kgpu"))
CONFIG = STATE_DIR / "config.json"
SESSION = STATE_DIR / "session.json"
UA = {"User-Agent": "kgpu/1.0", "ngrok-skip-browser-warning": "1"}


def die(msg):
    print(f"kgpu: {msg}", file=sys.stderr)
    sys.exit(1)


def load(p):
    return json.loads(p.read_text()) if p.exists() else {}


def save(p, data):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2))
    os.chmod(p, 0o600)


def kaggle(*args, capture=True):
    exe = shutil.which("kaggle") or die("kaggle CLI not found (pip install kaggle)")
    return subprocess.run([exe, *args], capture_output=capture, text=True)


def kaggle_user():
    out = kaggle("config", "view").stdout
    m = re.search(r"username:\s*(\S+)", out)
    return m.group(1) if m and m.group(1) != "None" else die("could not read Kaggle username (kaggle config view)")


def config():
    # priority: ~/.kgpu/config.json (kgpu init) > environment / .env > default
    cfg = load(CONFIG)
    for key, env, default in [("ngrok_authtoken", "NGROK_AUTHTOKEN", ""),
                              ("ngrok_domain", "NGROK_DOMAIN", ""),
                              ("slug", "KGPU_SLUG", "vscode-gpu-server")]:
        cfg[key] = cfg.get(key) or os.environ.get(env, "") or default
    return cfg


def copy_clipboard(text):
    if shutil.which("pbcopy"):
        subprocess.run(["pbcopy"], input=text, text=True)
        return True
    return False


def http(url, method="GET", timeout=15):
    req = urllib.request.Request(url, method=method, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read().decode(errors="replace")


# ---------------------------------------------------------------- commands
def cmd_init(a):
    cfg = config()
    # The ngrok token normally lives only in a Kaggle secret named "ngrok".
    # --ngrok-token stores one locally instead (it is then embedded in the private pushed script).
    if a.ngrok_token is not None:
        cfg["ngrok_authtoken"] = a.ngrok_token
    if a.domain is not None:
        cfg["ngrok_domain"] = a.domain
    if a.slug:
        cfg["slug"] = a.slug
    save(CONFIG, cfg)
    print(f"Saved to {CONFIG}")


def cmd_up(a):
    cfg = config()
    user = kaggle_user()
    ref = f"{user}/{cfg['slug']}"
    jtoken = secrets.token_urlsafe(32)

    src = (HERE / "kernel" / "server.py").read_text()
    for k, v in {"__JUPYTER_TOKEN__": jtoken, "__NGROK_TOKEN__": cfg["ngrok_authtoken"],
                 "__NGROK_DOMAIN__": cfg["ngrok_domain"], "__IDLE_SECONDS__": str(a.idle * 60)}.items():
        src = src.replace(k, v)

    meta = {
        "id": ref, "title": cfg["slug"], "code_file": "server.py",
        "language": "python", "kernel_type": "script", "is_private": True,
        "enable_gpu": not a.cpu, "enable_tpu": False, "enable_internet": True,
        "dataset_sources": a.dataset or [], "competition_sources": a.competition or [],
        "kernel_sources": [], "model_sources": a.model or [],
    }
    with tempfile.TemporaryDirectory() as d:
        os.chmod(d, 0o700)
        (Path(d) / "server.py").write_text(src)
        (Path(d) / "kernel-metadata.json").write_text(json.dumps(meta, indent=2))
        args = ["kernels", "push", "-p", d, "-t", str(int(a.hours * 3600))]
        if not a.cpu and a.accelerator:
            args += ["--accelerator", a.accelerator]
        print(f"Pushing {ref} ({'CPU' if a.cpu else a.accelerator}, max {a.hours}h, idle stop {a.idle}m)...")
        r = kaggle(*args)
    out = (r.stdout + r.stderr).strip()
    if r.returncode != 0 or "error" in out.lower():
        die(f"push failed:\n{out}")
    print(out)

    save(SESSION, {"ref": ref, "token": jtoken, "url": None, "started": time.time()})
    print("Waiting for Kaggle to start the session (usually 1-3 min)...")
    url = wait_for_url(ref, a.wait * 60)
    sess = load(SESSION)
    sess["url"] = url
    save(SESSION, sess)
    print_url(sess)


def wait_for_url(ref, timeout):
    deadline = time.time() + timeout
    while time.time() < deadline:
        p = subprocess.Popen([shutil.which("kaggle"), "kernels", "logs", "-f", ref],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        try:
            for line in p.stdout:
                if "KGPU_GPU=" in line:
                    print("  GPU:", line.split("KGPU_GPU=", 1)[1].strip().strip('"\\n,'))
                if "KGPU_ERROR=" in line:
                    p.kill()
                    err = line.split("KGPU_ERROR=", 1)[1].strip()
                    if "NO_NGROK_SECRET" in err:
                        die("the Kaggle notebook can't read its ngrok secret yet. One-time setup:\n"
                            f"  1. Open https://www.kaggle.com/code/{ref}/edit\n"
                            "  2. Add-ons > Secrets > Add secret: label  ngrok , value = your ngrok authtoken\n"
                            "     (https://dashboard.ngrok.com/get-started/your-authtoken)\n"
                            "  3. Make sure the secret's checkbox is ticked (attached to this notebook), then close the editor\n"
                            "  4. Run `kgpu up` again\n"
                            f"Details: {err}")
                    if "ERR_NGROK_334" in err:
                        die("your ngrok address is already in use by another tunnel "
                            "(e.g. an open Kaggle notebook running the old ngrok cell, or a previous kgpu session).\n"
                            "Stop that session (Kaggle: Run > Stop session, or `kgpu down`), then run `kgpu up` again.")
                    die("kernel error: " + err)
                m = re.search(r"KGPU_URL=(https://[^\s\"\\]+)", line)
                if m:
                    p.kill()
                    return m.group(1)
                if time.time() > deadline:
                    break
        finally:
            p.kill()
        # log stream ended before the URL appeared (still queued?) - check and retry
        st = kaggle("kernels", "status", ref).stdout.strip()
        if re.search(r"(error|cancel|complete)", st, re.I) and "running" not in st.lower():
            die(f"session ended before it was ready: {st}\nSee: kaggle kernels logs {ref}")
        time.sleep(10)
    die(f"timed out waiting for the session. Check: kaggle kernels status {ref}")


def print_url(sess):
    vs = f"{sess['url']}/?token={sess['token']}"
    copied = copy_clipboard(vs)
    print("\nReady. In VS Code: Select Kernel -> Existing Jupyter Server -> paste:\n")
    print("  " + vs + ("\n\n(copied to clipboard)" if copied else ""))
    print("\nThen pick 'Python 3'. Run `kgpu down` when finished to stop using GPU quota.")


def cmd_url(a):
    sess = load(SESSION)
    if not sess.get("url"):
        die("no active session - run: kgpu up")
    print_url(sess)


def cmd_status(a):
    sess = load(SESSION)
    if not sess:
        die("no session recorded")
    print("Kaggle:", kaggle("kernels", "status", sess["ref"]).stdout.strip())
    if sess.get("url"):
        try:
            code, body = http(f"{sess['url']}/api/kernels?token={sess['token']}")
            print(f"Jupyter: reachable ({len(json.loads(body))} kernel(s) running)")
        except Exception as e:
            print(f"Jupyter: not reachable ({e})")
        print(f"Up for {int((time.time() - sess['started']) / 60)} min")


def cmd_down(a):
    sess = load(SESSION)
    if not sess.get("url"):
        die("no active session")
    try:
        http(f"{sess['url']}/api/shutdown?token={sess['token']}", method="POST")
        print("Shutdown sent - Jupyter stops and the Kaggle run ends within ~10s.")
    except urllib.error.URLError as e:
        print(f"Could not reach the server ({e}); it may already be stopped.")
    SESSION.unlink(missing_ok=True)


def main():
    p = argparse.ArgumentParser(prog="kgpu", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="optional: save settings")
    s.add_argument("--ngrok-token", help="store the token locally instead of using the Kaggle secret ('' clears it)")
    s.add_argument("--domain", help="ngrok domain to use (optional; free accounts get one automatically)")
    s.add_argument("--slug", help="Kaggle notebook name to use (default vscode-gpu-server)")
    s.set_defaults(fn=cmd_init)

    s = sub.add_parser("up", help="start a Kaggle GPU Jupyter session")
    s.add_argument("--accelerator", default="NvidiaTeslaT4", help="e.g. NvidiaTeslaT4 (T4 x2), NvidiaTeslaP100")
    s.add_argument("--cpu", action="store_true", help="no GPU")
    s.add_argument("--hours", type=float, default=4, help="hard time limit (default 4)")
    s.add_argument("--idle", type=int, default=30, help="auto-stop after N idle minutes (default 30)")
    s.add_argument("--wait", type=int, default=10, help="minutes to wait for startup (default 10)")
    s.add_argument("--dataset", action="append", help="attach a dataset, owner/name (repeatable)")
    s.add_argument("--competition", action="append", help="attach competition data (repeatable)")
    s.add_argument("--model", action="append", help="attach a model, owner/model/framework/variation (repeatable)")
    s.set_defaults(fn=cmd_up)

    for name, fn in [("url", cmd_url), ("status", cmd_status), ("down", cmd_down)]:
        sub.add_parser(name).set_defaults(fn=fn)

    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
