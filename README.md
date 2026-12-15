# kgpu

Run VS Code Jupyter notebooks on a free Kaggle GPU.

`kgpu up` starts a private Kaggle session with a GPU, runs a Jupyter server there, and exposes it through an
ngrok tunnel. Connect VS Code to the printed URL and your cells run on Kaggle.

## Architecture

```
 Your machine                                  Kaggle (private session, GPU)
┌──────────────────┐   1. push script        ┌──────────────────────────────┐
│  kgpu            │ ──────────────────────▶ │  kernel/server.py            │
│                  │ ◀────────────────────── │   ├─ Jupyter (localhost)     │
│                  │   2. tunnel URL (logs)  │   └─ ngrok tunnel            │
└──────────────────┘                         └──────────────▲───────────────┘
┌──────────────────┐   3. HTTPS + token                     │
│  VS Code         │ ───────────────────────────────────────┘
└──────────────────┘
```

1. `kgpu` pushes `kernel/server.py` to Kaggle as a private script, with a new random Jupyter token.
2. On Kaggle, the script starts Jupyter, opens an ngrok tunnel, and prints the public URL to the session logs.
   `kgpu` reads the URL from the logs.
3. VS Code connects to the URL. Every request needs the token.

The session stops when you run `kgpu down`, after 30 idle minutes, or at the 4-hour limit, whichever comes first.

## Requirements

- Python 3.9+ and the Kaggle CLI: `make install`
- A Kaggle API token in `~/.kaggle/` ([Kaggle → Settings → API](https://www.kaggle.com/settings))
- A free [ngrok authtoken](https://dashboard.ngrok.com/get-started/your-authtoken)

## Setup

1. Run `make up`. The first run creates the Kaggle notebook and stops, because it has no ngrok token yet.
2. Open the notebook link it prints. Go to **Add-ons → Secrets**, add a secret named `ngrok` with your authtoken,
   and make sure it is attached to the notebook.
3. Run `make up` again.

## Usage

```bash
make up                                   # start a session and copy the VS Code URL
make up ARGS="--dataset owner/name --hours 2"
make url                                  # show the URL again
make status                               # session and Jupyter status
make down                                 # stop the session
```

In VS Code: **Select Kernel → Existing Jupyter Server**, then paste the URL.

| Option | Default | Description |
|---|---|---|
| `--accelerator` | `NvidiaTeslaT4` | GPU type (`NvidiaTeslaP100`, ...) |
| `--cpu` | off | Run without a GPU |
| `--hours` | `4` | Hard time limit |
| `--idle` | `30` | Stop after this many idle minutes |
| `--dataset` / `--competition` / `--model` | none | Attach Kaggle data, available under `/kaggle/input` |

Save your work in `/kaggle/working`. Kaggle keeps that folder as the session's output, and you can download it with
`kaggle kernels output <user>/vscode-gpu-server -p ./out`.

## Configuration

Settings are optional. Run `make env` to create a `.env` file (git-ignored):

| Variable | Description |
|---|---|
| `NGROK_AUTHTOKEN` | Use a local token instead of the Kaggle secret |
| `NGROK_DOMAIN` | Fixed ngrok domain |
| `KGPU_SLUG` | Kaggle notebook name (default `vscode-gpu-server`) |

Precedence: `kgpu init` settings, then environment variables, then `.env`.

## Docker

```bash
make docker-build
make docker-up
```

Docker uses the same `~/.kaggle`, `~/.kgpu` and `.env` as the local CLI.

## Security

- Jupyter is reachable only through the tunnel and requires a random token that is new for each session.
- By default the ngrok token stays in Kaggle Secrets and is never stored locally or in the pushed script.
- The Kaggle notebook is private. Keep it private.
- Local config files are readable only by you.

## Project layout

```
kgpu.py             CLI
kernel/server.py    Script that runs on Kaggle
Makefile            Shortcuts
.env.example        Optional settings template
Dockerfile          Container image
LICENSE             MIT License
legacy/             Earlier manual setup (not used)
```

## Notes

- A free ngrok account allows one tunnel at a time. Stop other tunnels before `make up`.
- GPU time counts toward your weekly Kaggle quota.
- This is not an official Kaggle feature.

## License

Released under the [MIT License](LICENSE).
