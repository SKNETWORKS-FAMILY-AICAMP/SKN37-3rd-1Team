import time


def mark(state, name):
    return list(state.get('trace',[])) + [name]


def finish(state):
    return {'elapsed_time':time.perf_counter()-state['started_at']}


def failure(state, status, exc=None):
    # Exception bodies may contain API keys and request bodies: retain type only.
    return {'status':status, 'error':type(exc).__name__ if exc else '',
            'answer':'', 'documents':[], 'context':'', 'sources':[]}
