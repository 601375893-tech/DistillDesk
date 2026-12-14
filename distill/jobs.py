"""Persistent, single-worker local extraction queue; evidence and success commit together."""
import json
import queue
import threading
import uuid
from pathlib import Path

from .core import _now, _require_id, TRANSCRIPT_METHODS
from . import library


class ExtractionJobs:
    def __init__(self, store, extractor=None):
        self.store = store
        if extractor is None:
            def extractor(path, output):
                from .media import extract
                return extract(path, output)
        self.extractor = extractor
        self.pending = queue.Queue()
        with store._transaction() as conn:
            conn.execute('''CREATE TABLE IF NOT EXISTS extraction_jobs (
                id TEXT PRIMARY KEY, source_id INTEGER NOT NULL,
                status TEXT NOT NULL, error TEXT, result TEXT,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL)''')
            conn.execute("UPDATE extraction_jobs SET status='FAILED', error=?, updated_at=? WHERE status IN ('QUEUED','RUNNING')",
                         ('服务重启中断了处理，原件和旧证据已保留，请重试。', _now()))
        self.worker = threading.Thread(target=self._loop, daemon=True, name='media-extraction')
        self.worker.start()

    @staticmethod
    def _dict(row):
        if row is None:
            return None
        value = dict(row)
        value['result'] = json.loads(value['result']) if value['result'] else None
        return value

    def latest(self, source_id):
        source_id = _require_id(source_id, 'source_id')
        with self.store._transaction() as conn:
            self.store._require_source(conn, source_id)
            return self._dict(conn.execute('SELECT * FROM extraction_jobs WHERE source_id=? ORDER BY rowid DESC LIMIT 1', (source_id,)).fetchone())

    def start(self, source_id, force=False):
        source_id = _require_id(source_id, 'source_id')
        with self.store._transaction() as conn:
            source = self.store._require_source(conn, source_id)
            library.require_active(conn, [source_id])
            if source['kind'] != 'media':
                raise ValueError('自动媒体提取当前支持图片和音视频。')
            previous = conn.execute('SELECT * FROM extraction_jobs WHERE source_id=? ORDER BY rowid DESC LIMIT 1', (source_id,)).fetchone()
            if previous and (previous['status'] in ('QUEUED', 'RUNNING') or (previous['status'] == 'SUCCEEDED' and not force)):
                return self._dict(previous)
            job_id = uuid.uuid4().hex
            now = _now()
            conn.execute('INSERT INTO extraction_jobs VALUES(?,?,?,NULL,NULL,?,?)', (job_id, source_id, 'QUEUED', now, now))
            result = self._dict(conn.execute('SELECT * FROM extraction_jobs WHERE id=?', (job_id,)).fetchone())
        self.pending.put((job_id, source_id))
        return result

    def _loop(self):
        while True:
            job_id, source_id = self.pending.get()
            try:
                self._run(job_id, source_id)
            finally:
                self.pending.task_done()

    def _run(self, job_id, source_id):
        try:
            with self.store._transaction() as conn:
                conn.execute("UPDATE extraction_jobs SET status='RUNNING',updated_at=? WHERE id=?", (_now(), job_id))
            source = self.store.get_source(source_id)
            output = self.store.root / 'extractions' / job_id
            output.mkdir(parents=True, exist_ok=True)
            result = self.extractor(Path(source['path']), output)
            text, method = result.get('text'), result.get('method')
            if not isinstance(text, str) or not text.strip() or method not in TRANSCRIPT_METHODS:
                raise ValueError('未取得有效文字证据；请检查音轨、画面或补充人工文字。')
            metadata = {k: v for k, v in result.items() if k != 'text'}
            metadata['output_dir'] = str(output.resolve())
            encoded = json.dumps(metadata, ensure_ascii=False)
            with self.store._transaction() as conn:
                self.store._append_extraction(conn, source_id, text, method)
                conn.execute("UPDATE sources SET status='READY',updated_at=? WHERE id=?", (_now(), source_id))
                self.store._event(conn, None, 'automatic_extraction', 'OK', job_id, source_id)
                conn.execute("UPDATE extraction_jobs SET status='SUCCEEDED',result=?,error=NULL,updated_at=? WHERE id=?", (encoded, _now(), job_id))
        except Exception as exc:
            with self.store._transaction() as conn:
                conn.execute("UPDATE extraction_jobs SET status='FAILED',error=?,updated_at=? WHERE id=?", (str(exc)[:2000], _now(), job_id))
                self.store._event(conn, None, 'automatic_extraction', 'ERROR', str(exc)[:2000], source_id)
