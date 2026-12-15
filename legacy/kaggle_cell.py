# Paste this into ONE cell of your Kaggle notebook (GPU + Internet ON) and run it.
!pip install -q ngrok
import ngrok, re, subprocess
from kaggle_secrets import UserSecretsClient
s = UserSecretsClient()
ps = subprocess.run(["ps", "aux"], capture_output=True, text=True).stdout
m = re.search(r"base_url[= ]+(\S+)", ps)
base = m.group(1).rstrip("/") if m else ""
listener = await ngrok.forward(8888, authtoken=s.get_secret("ngrok"), basic_auth=[s.get_secret("http-auth")])
print("Run on your Mac:")
print(f"~/kaggle-vscode/kaggle-tunnel.sh {listener.url()} {base}")
