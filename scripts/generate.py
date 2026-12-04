"""Seedance and MiniMax via the MIDCODE async API. Python 3.11+, curl; no third-party packages."""
import tomllib
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.parse import urlsplit, quote

MODELS = {
    "seedance-2.0-fast": ("480p","720p"),
    "seedance-2.0-mini": ("480p","720p"),
    "seedance-2.5-flash-x": ("480p","720p"),
    "seedance-2.5": ("480p","720p","1080p"),
    "minimax-h3-hq": ("480p","768p","1088p","1440p"),
}

def configuration():
    key = os.getenv("MIDCODE_API_KEY")
    if not key:
        root = Path(os.getenv("CODEX_HOME") or Path.home() / ".codex")
        config = tomllib.loads((root / "config.toml").read_text(encoding="utf-8-sig"))
        provider = config.get("model_providers", {}).get(config.get("model_provider"), {})
        base = urlsplit(provider.get("base_url", ""))
        if base.scheme == "https" and base.hostname in {"ai.midcode.cc", "midcode.cc"}:
            if provider.get("env_key"):
                key = os.getenv(provider["env_key"])
            elif provider.get("requires_openai_auth"):
                key = json.loads((root / "auth.json").read_text(encoding="utf-8-sig")).get("OPENAI_API_KEY")
    if not key:
        raise ValueError("Configure your MIDCODE provider API key in Codex or set MIDCODE_API_KEY.")
    return "https://ai.midcode.cc/v1", key

def api(endpoint, key, path, payload=None):
    lines = ['url = ' + json.dumps(endpoint + path), 'header = ' + json.dumps('Authorization: Bearer ' + key)]
    if payload is not None:
        lines += ['header = "Content-Type: application/json"', 'data-binary = ' + json.dumps(json.dumps(payload, ensure_ascii=True))]
    for attempt in range(3 if payload is None else 1):
        result = subprocess.run(['curl', '--silent', '--show-error', '--max-time', '90', '--config', '-', '--write-out', '\n%{http_code}'], input='\n'.join(lines), capture_output=True, encoding='utf-8')
        if not result.returncode:
            break
        if payload is None and attempt < 2:
            time.sleep(2)
    if result.returncode:
        detail = result.stderr.replace(key, '[REDACTED]')[:500]
        hint = 'Submission may have been accepted; do not automatically resubmit.' if payload is not None else 'Retry this read-only query; do not generate again.'
        raise RuntimeError('Network failure (curl ' + str(result.returncode) + '): ' + detail + ' ' + hint)
    body, status = result.stdout.rsplit('\n', 1)
    try:
        data = json.loads(body.replace(key, '[REDACTED]'))
    except ValueError:
        raise RuntimeError('HTTP ' + status + ': non-JSON response (body suppressed).')
    if not 200 <= int(status) < 300:
        raise RuntimeError('HTTP ' + status + ': ' + json.dumps(data, ensure_ascii=False)[:1200])
    return data

def payload(args):
    duration = args.duration if args.duration is not None else 5
    if duration < 1 or args.resolution not in MODELS[args.model]:
        raise ValueError("Unsupported duration or resolution for this model.")
    if not args.prompt or not args.prompt.strip():
        raise ValueError("A prompt is required.")
    data = dict(model=args.model, prompt=args.prompt, duration=str(duration), resolution=args.resolution, aspect_ratio=args.ratio)
    if args.model == "minimax-h3-hq":
        if args.ratio not in ("16:9","9:16") or not 5 <= duration <= 15 or args.video_url or len(args.image_url) > 1:
            raise ValueError("MiniMax supports 16:9 or 9:16, 5–15 seconds and one first-frame image on this route.")
        width = {"480p":864,"768p":1360,"1088p":1920,"1440p":2560}[args.resolution]
        height = int(args.resolution[:-1])
        data["size"] = f"{width}x{height}" if args.ratio == "16:9" else f"{height}x{width}"
    for field, values in [("refer_images", args.image_url), ("refer_videos", args.video_url)]:
        for url in values:
            parsed = urlsplit(url)
            if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
                raise ValueError('Reference media must be public HTTPS URLs without embedded credentials.')
        if values:
            if args.model == "minimax-h3-hq":
                data["input_reference"] = values[0]
            else:
                data[field] = values
    return data

def save(path, data):
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)

def download(url, out):
    parsed = urlsplit(url)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Task completed but no directly downloadable media URL was returned. Keep the job ID for delivery follow-up.")
    if out.exists():
        raise ValueError('Output already exists; select a new output path.')
    out.parent.mkdir(parents=True, exist_ok=True)
    partial = out.with_suffix(out.suffix + '.part')
    # Never forward the API Authorization header to a media/CDN URL.
    result = subprocess.run(['curl', '--fail', '--silent', '--show-error', '--location', '--proto', '=http,https', '--proto-redir', '=http,https', '--max-time', '600', '--config', '-', '--output', str(partial)], input='url = ' + json.dumps(url), capture_output=True, encoding='utf-8')
    if result.returncode:
        raise RuntimeError('Video download failed; resume polling the saved job, do not resubmit.')
    with partial.open('rb') as stream:
        header = stream.read(64)
    if len(header) < 12 or header[4:8] != b'ftyp':
        raise RuntimeError('Downloaded content is not an MP4 container; retained .part for inspection.')
    partial.replace(out)
    return {'path': str(out.resolve()), 'bytes': out.stat().st_size, 'container': 'mp4', 'decoded': False}

def poll(endpoint, key, job, path, timeout, interval, out):
    if job['endpoint'] != endpoint:
        raise ValueError('Job endpoint differs from current provider. Restore original configuration.')
    task_id = job.get('task_id')
    if not task_id:
        raise ValueError('No task ID saved; inspect provider task history before any new submission.')
    deadline = time.monotonic() + timeout
    while True:
        result = api(endpoint, key, '/tasks/' + quote(str(task_id), safe=''))
        job['result'] = result
        save(path, job)
        status = result.get('status')
        print(json.dumps({'task_id': task_id, 'status': status, 'msg': result.get('msg')}, ensure_ascii=False), flush=True)
        if status == 3:
            return 2
        if status == 2:
            url = result.get('url') or (result.get('result') or {}).get('url')
            if not isinstance(url, str) or not url:
                raise RuntimeError('Task completed without a downloadable URL.')
            if out:
                job['download'] = download(url, Path(out))
                save(path, job)
                print(json.dumps(job['download'], ensure_ascii=False))
            return 0
        if time.monotonic() >= deadline:
            print('Still pending. Resume with poll --job; do not generate again.', flush=True)
            return 3
        time.sleep(min(interval, max(0, deadline - time.monotonic())))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['models', 'estimate', 'generate', 'poll'])
    parser.add_argument('--model', choices=list(MODELS))
    parser.add_argument('--prompt')
    parser.add_argument('--duration', type=int)
    parser.add_argument('--ratio', choices=['16:9', '9:16', '1:1', '4:3', '3:4', '21:9', 'adaptive'], default='16:9')
    parser.add_argument('--resolution', default='480p')
    for kind in ['image', 'video']:
        parser.add_argument('--' + kind + '-url', action='append', default=[])
    parser.add_argument('--job', type=Path)
    parser.add_argument('--out')
    parser.add_argument('--wait', type=int, default=1800)
    parser.add_argument('--interval', type=int, default=15)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    if args.wait < 0 or args.interval < 1:
        parser.error('wait must be nonnegative; interval must be positive.')
    if args.command in ('generate', 'poll') and not args.job:
        parser.error('--job is required for generate/poll.')
    if args.command in ('generate', 'estimate') and not args.model:
        parser.error('--model is required; do not assume every listed channel currently generates videos.')
    data = payload(args) if args.command in ('estimate', 'generate') else None
    if args.dry_run:
        print(json.dumps(data or {'command': args.command}, ensure_ascii=False, indent=2))
        return 0
    endpoint, key = configuration()
    if args.command == 'models':
        result = api(endpoint.removesuffix('/v1'), key, '/api/user/channels')
        print(json.dumps([x for x in result.get('channels', []) if x.get('routing_model') in MODELS], ensure_ascii=False, indent=2))
        return 0
    if args.command == 'estimate':
        print(json.dumps(api(endpoint, key, '/estimate?type=video', data), ensure_ascii=False))
        return 0
    if args.command == 'generate':
        if args.out and Path(args.out).exists():
            raise ValueError('Output already exists.')
        args.job.parent.mkdir(parents=True, exist_ok=True)
        job = {'endpoint': endpoint, 'request': data, 'submission': 'started', 'created_at': time.time()}
        # Exclusive creation blocks accidental duplicate submission using the same job file.
        with args.job.open('x', encoding='utf-8') as stream:
            json.dump(job, stream, ensure_ascii=False, indent=2)
        result = api(endpoint, key, '/video', data)
        job['submission_response'] = result
        job['task_id'] = result.get('task_id')
        save(args.job, job)
        print(json.dumps({'task_id': job['task_id'], 'job': str(args.job.resolve())}), flush=True)
    else:
        job = json.loads(args.job.read_text(encoding='utf-8'))
    return poll(endpoint, key, job, args.job, args.wait, args.interval, args.out)

if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, OSError, RuntimeError) as exc:
        # Configuration parser errors can contain source text: never echo those.
        if isinstance(exc, json.JSONDecodeError):
            print('Configuration or job JSON could not be parsed; contents suppressed.', file=sys.stderr)
        else:
            print(str(exc), file=sys.stderr)
        sys.exit(1)
