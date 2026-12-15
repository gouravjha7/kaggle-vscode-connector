# Runs INSIDE Kaggle (pushed by kgpu). Starts a Jupyter server on the GPU machine
# and exposes it through an ngrok HTTPS tunnel so VS Code can use it as a remote kernel.
# Placeholders (__X__) are filled in by kgpu at push time.
import os, subprocess, sys, time

JUPYTER_TOKEN = "__JUPYTER_TOKEN__"
NGROK_TOKEN = "__NGROK_TOKEN__"
NGROK_DOMAIN = "__NGROK_DOMAIN__"
IDLE_SECONDS = int("__IDLE_SECONDS__")
PORT = 8890


def log(msg):
    print(msg, flush=True)


if not NGROK_TOKEN:
    try:  # default: read the Kaggle secret named "ngrok" attached to this notebook
        from kaggle_secrets import UserSecretsClient
        NGROK_TOKEN = UserSecretsClient().get_secret("ngrok")
    except Exception as e:
        log(f"KGPU_ERROR=NO_NGROK_SECRET ({str(e)[:200]})")
        sys.exit(1)

subprocess.run([sys.executable, "-m", "pip", "install", "-q", "ngrok"], check=True)
import ngrok  # noqa: E402

try:
    import jupyter_server  # noqa: F401
    cmd, app = [sys.executable, "-m", "jupyter_server"], "ServerApp"
except ImportError:
    cmd, app = [sys.executable, "-m", "notebook"], "NotebookApp"

os.makedirs("/kaggle/working", exist_ok=True)
server = subprocess.Popen(cmd + [
    "--no-browser", "--ip=127.0.0.1", f"--port={PORT}", "--allow-root",
    f"--{app}.token={JUPYTER_TOKEN}",
    f"--{app}.password=",
    f"--{app}.allow_origin=*",
    f"--{app}.root_dir=/kaggle/working" if app == "ServerApp" else f"--{app}.notebook_dir=/kaggle/working",
    f"--{app}.shutdown_no_activity_timeout={IDLE_SECONDS}",
    f"--MappingKernelManager.cull_idle_timeout={IDLE_SECONDS}",
    "--MappingKernelManager.cull_interval=60",
])

# wait for Jupyter to come up
import urllib.request  # noqa: E402
for _ in range(120):
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api", timeout=2)
        break
    except Exception:
        if server.poll() is not None:
            log("KGPU_ERROR=jupyter exited during startup")
            sys.exit(1)
        time.sleep(1)

try:
    gpu = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                         capture_output=True, text=True).stdout.strip().replace("\n", " | ")
except FileNotFoundError:
    gpu = "none"
log(f"KGPU_GPU={gpu or 'none'}")

kw = {"authtoken": NGROK_TOKEN}
if NGROK_DOMAIN:
    kw["domain"] = NGROK_DOMAIN
try:
    listener = ngrok.forward(PORT, **kw)
except Exception as e:
    log(f"KGPU_ERROR=ngrok failed: {str(e)[:300]}")
    server.terminate()
    sys.exit(1)

log(f"KGPU_URL={listener.url()}")
log(f"KGPU_READY idle-shutdown={IDLE_SECONDS}s")

# Stay alive until Jupyter exits (idle timeout, or `kgpu down` calls /api/shutdown).
while server.poll() is None:
    time.sleep(10)
log("KGPU_STOPPED")
