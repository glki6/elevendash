"""Coaching with your own AI, connected: the app gives the brief to an AI model you point it at, and its answer goes
through the same checks as one pasted back. Copy and paste stays; this saves the two pastes.

Any server that takes OpenAI's chat request works: POST <address>/chat/completions with {model, messages}, answering
with choices[0].message.content. Many run on your own computer (Ollama, LM Studio, llama.cpp's llama-server, LocalAI,
vLLM); online ones (OpenAI, OpenRouter, Groq and the like) take a key. The app sends the brief and, when the answer
does not pass the checks, the fix message once, in the same conversation: the same text you would paste, so match data
and passages from your own books, never log lines, tokens or account details. Set on the computer only (Coaching with
your own AI › Connect your AI); the key never leaves the app: the page is told only that one is set, and backups and
bug reports leave it out.

Settings, in elevendash.json: ai_url, ai_model, ai_key.
"""
import json
import re
import urllib.error
import urllib.parse
import urllib.request

from . import speech

FIELDS = {'ai_url': 300, 'ai_model': 120, 'ai_key': 400}
TIMEOUT = 900                   # a model on your own computer can take minutes over a Detailed brief
TRY_TIMEOUT = 120               # Save and try: loading a model can take a while too
MAX_ANSWER = 1 << 20
TRY = 'Reply with the single word: ready'
THINKING = re.compile(r'^\s*<think>.*?</think>', re.S)
CUT = 0.8               # tokens a word below which a server must have cut what it was sent (text runs 1.3 and up)


class ModelError(Exception):
    """What went wrong, in words for the person using the app."""


def endpoint(url):
    """The full address to send to: as typed, if it ends in /chat/completions; else the base an OpenAI client takes
    (…/v1) with /chat/completions after it; a bare host gets /v1/chat/completions. '' for none."""
    u = (url or '').strip()
    if not u:
        return ''
    if '://' not in u:
        u = 'http://' + u
    try:
        p = urllib.parse.urlsplit(u)
        p.port                                  # a port that is not a number raises here
    except ValueError:
        raise ValueError('That AI address is not one the app can use') from None
    if p.scheme not in ('http', 'https') or not p.hostname:
        raise ValueError('The AI address must start with http:// or https://')
    if p.username or p.password:
        raise ValueError('Put the key in the Key box, not in the address')
    path = p.path.rstrip('/')
    if not path.endswith('/chat/completions'):
        path = (path or '/v1') + '/chat/completions'
    return urllib.parse.urlunsplit((p.scheme, p.netloc, path, p.query, ''))


def is_local(url):
    """True when the model runs on this computer or the home network; False for anything that may be online."""
    try:
        host = (urllib.parse.urlsplit(endpoint(url)).hostname or '').lower()
    except ValueError:
        return False
    return speech.local_host(host)


def clean(body, before=None):
    """The AI settings in a settings request: {key: value} to save. An empty key box keeps the key saved, unless the
    address now points at another server (before: the settings saved till now): a key is never sent to a server it
    was not given for."""
    out = {}
    for k, most in FIELDS.items():
        if k not in body:
            continue
        v = body[k]
        if not isinstance(v, str):
            raise ValueError(f'{k} must be text')
        v = v.strip()
        if len(v) > most or any(ord(ch) < 32 for ch in v):
            raise ValueError(f'{k} is too long or holds a character it cannot')
        if k == 'ai_url' and v:
            endpoint(v)                         # refused here, not when the brief goes
        if k == 'ai_key' and not v:
            continue
        out[k] = v
    if 'ai_url' in out and 'ai_key' not in out and before and before.get('ai_key') \
            and host_of(out['ai_url']) != host_of(before.get('ai_url') or ''):
        out['ai_key'] = ''
    if body.get('ai_forget'):                  # Remove: every AI setting, the key too
        out = {k: '' for k in FIELDS}
    return out


def view(config, remote=False):
    """What the page is told. The phone hears only that a model is set and whether it may be online, never the
    address; the key is never sent anywhere."""
    url = config.get('ai_url') or ''
    if remote:
        return {'on': bool(url), 'local': is_local(url) if url else True}
    return {'on': bool(url), 'url': url, 'model': config.get('ai_model') or '', 'key': bool(config.get('ai_key')),
            'local': is_local(url) if url else True, 'host': host_of(url)}


def host_of(url):
    try:
        return urllib.parse.urlsplit(endpoint(url)).netloc if url else ''
    except ValueError:
        return ''


def _text(content):
    """The answer's text: a string, or the text parts of a list of parts (as some servers send it)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return ''.join(p.get('text', '') for p in content if isinstance(p, dict) and isinstance(p.get('text'), str))
    return ''


def ask(config, messages, timeout=TIMEOUT):
    """The model's answer (text) to a conversation [{'role', 'content'}, …], from the server set in config."""
    url = endpoint(config.get('ai_url'))
    if not url:
        raise ModelError('No AI is connected')
    body = {'messages': messages, 'stream': False}
    if config.get('ai_model'):
        body['model'] = config['ai_model']
    req = urllib.request.Request(url, data=json.dumps(body).encode('utf-8'), method='POST',
                                 headers={'Content-Type': 'application/json', 'User-Agent': 'elevendash'})
    if config.get('ai_key'):
        req.add_unredirected_header('Authorization', 'Bearer ' + config['ai_key'])     # never sent on to a redirect
    host = urllib.parse.urlsplit(url).netloc
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(MAX_ANSWER + 1)
    except urllib.error.HTTPError as e:
        why = {401: ': check the key', 403: ': check the key', 404: ': check the address and the model',
               429: ': it is busy or out of credit; try again later'}.get(e.code, '')
        said = ''
        try:
            detail = json.loads(e.read(4096).decode('utf-8', 'replace'))
            err = detail.get('error') if isinstance(detail, dict) else None
            said = (err.get('message') if isinstance(err, dict) else err) or ''
        except (ValueError, OSError, AttributeError):
            pass
        said = ' '.join(str(said).split())[:200]
        raise ModelError(f'Your AI at {host} answered {e.code}{why}' + (f' ({said})' if said else '')) from None
    except (urllib.error.URLError, OSError) as e:
        reason = getattr(e, 'reason', e)
        if 'timed out' in str(reason):
            raise ModelError(f'Your AI at {host} did not answer within {timeout // 60} minutes') from None
        raise ModelError(f'Your AI at {host} does not answer. Is it running?') from None
    if len(raw) > MAX_ANSWER:
        raise ModelError('Your AI sent back more than a plan could need')
    try:
        got = json.loads(raw.decode('utf-8'))
        msg = got['choices'][0]['message']
    except (ValueError, KeyError, IndexError, TypeError, UnicodeDecodeError):
        raise ModelError(f'The server at {host} did not answer as an OpenAI-style chat server: check the address') from None
    # A local server whose context length is shorter than the brief cuts it without saying so (Ollama by default):
    # most report how many tokens they read, and a brief is well over one token a word.
    usage = got.get('usage') if isinstance(got, dict) else None
    read = usage.get('prompt_tokens') if isinstance(usage, dict) else None
    words = sum(len(str(m.get('content') or '').split()) for m in messages)
    if isinstance(read, int) and 0 < read < CUT * words:
        need = -(-(words * 3 // 2 + 4000) // 1000) * 1000
        raise ModelError(f'Your AI at {host} read only {read:,} tokens of {words:,} words, so it cut the brief: its '
                         f'context length is too short. Raise it to {need:,} tokens or more (Ollama: '
                         'OLLAMA_CONTEXT_LENGTH; LM Studio: Context Length when loading the model), or pick a shorter brief')
    text = _text(msg.get('content')) if isinstance(msg, dict) else ''
    if not text.strip() and isinstance(msg, dict):
        text = _text(msg.get('reasoning_content'))      # a reasoning model that left its answer in its reasoning
    text = THINKING.sub('', text)                       # a reasoning model's thinking, sent in the answer itself
    if not text.strip():
        raise ModelError('Your AI sent back an empty answer')
    return text


def conversation(config, brief, check, fixes=1, stage=None):
    """Ask my AI: send the brief, check(answer) -> {'ok', 'fix', ...}; when the answer does not pass and there is a
    fix message, send it back in the same conversation (as the player would paste it), at most fixes times. Returns
    (answer, rounds, the last check's result). stage(name), when given, hears 'asking', 'checking' and 'fixing'."""
    talk = [{'role': 'user', 'content': brief}]
    rounds = 0
    while True:
        if stage:
            stage('fixing' if rounds else 'asking')
        answer = ask(config, talk)
        rounds += 1
        if stage:
            stage('checking')
        got = check(answer)
        if got.get('ok') or rounds > fixes or not got.get('fix'):
            return answer, rounds, got
        talk += [{'role': 'assistant', 'content': answer}, {'role': 'user', 'content': got['fix']}]


def check(config):
    """Save and try: a one-line question, to see the server, the model and the key work. Returns the reply."""
    return ' '.join(ask(config, [{'role': 'user', 'content': TRY}], timeout=TRY_TIMEOUT).split())[:120]
