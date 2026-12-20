# Running the worker on AWS (EC2 + systemd)

One small server (Amazon Linux 2023, Graviton `t4g.small`) runs `python -m worker.run --watch` as a systemd service.
No inbound ports. It only calls out to Supabase (Postgres, 5432) and OpenAI (443).

| File | What it does |
|---|---|
| `bootstrap.sh` | First boot: installs Python 3.12, clones `main`, builds the venv, installs and starts the service |
| `kirana-worker.service` | The systemd unit: runs the worker as user `kirana`, restarts it after a crash or reboot |
| `fetch-env.sh` | Before each start, copies the `/kirana/*` Parameter Store entries into `/run/kirana/worker.env` (RAM, mode 600) |
| `deploy.sh` | Pull the latest `main`, reinstall packages, **restart** (always: a running process keeps old code) |

Secrets live only in Parameter Store (`/kirana/DATABASE_URL`, `/kirana/OPENAI_API_KEY`, plus `LLM_MODEL`,
`KIRANA_LLM_MAX_CALLS`, `SUPABASE_PROJECT_REF`). The instance role may read `/kirana/*` and nothing else.

## Start and stop (on the server, through Session Manager)

| Action | Command |
|---|---|
| Start | `sudo systemctl start kirana-worker` |
| Stop | `sudo systemctl stop kirana-worker` |
| Restart | `sudo systemctl restart kirana-worker` |
| Status | `systemctl status kirana-worker` |
| Live logs | `journalctl -u kirana-worker -f` |
| Last cycles | `tail -5 /opt/kirana/app/data/cache/runs.log` |
| Keep it from starting at boot | `sudo systemctl disable kirana-worker` |
| Update to the latest code | `sudo /opt/kirana/app/ops/aws/deploy.sh` |

From your own computer (AWS CLI, no shell on the server): use `aws ssm send-command --instance-ids <id>
--document-name AWS-RunShellScript --parameters 'commands=["systemctl stop kirana-worker"]'` (or `start`).
To stop paying for the server itself: `aws ec2 stop-instances --instance-ids <id>`; `start-instances` brings it back
and the service starts by itself.

## One runner only
Never run this and a second worker (for example on a laptop) at the same time. Two runners publish over each other,
and an out-of-date one writes old text back.
