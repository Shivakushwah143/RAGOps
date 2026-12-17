"""Prepare official self-hosted Langfuse on demand; no automatic Docker start."""
import subprocess, secrets, pathlib
root=pathlib.Path(__file__).resolve().parents[1]/'langfuse'/'upstream'
if not root.exists():subprocess.run(['git','clone','--depth','1','https://github.com/langfuse/langfuse.git',str(root)],check=True)
env=root/'.env'
if not env.exists():
    values={'NEXTAUTH_SECRET':secrets.token_hex(32),'SALT':secrets.token_hex(32),'ENCRYPTION_KEY':secrets.token_hex(32),'TELEMETRY_ENABLED':'false','LANGFUSE_ENABLE_EXPERIMENTAL_FEATURES':'false','NEXTAUTH_URL':'http://localhost:3000','HOST_IP':'127.0.0.1','NODE_OPTIONS':'--max-old-space-size=512','MINIO_PORT':'9091'}
    env.write_text(''.join(f'{k}={v}\n' for k,v in values.items()))
print('Official compose directory:',root)
print('Inspect upstream compose and follow current official local instructions before starting. Stop RAGOps and Prometheus first. Never expose the demo stack publicly.')
print('cd langfuse/upstream; docker compose up -d')
