import tempfile
import unittest
from pathlib import Path
from distill import Store
from distill.jobs import ExtractionJobs


class JobTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name))
        file = Path(self.tmp.name) / 'clip.mp4'
        file.write_bytes(b'test fixture')
        self.source = self.store.import_file(file)

    def tearDown(self):
        self.tmp.cleanup()

    def test_success_is_persistent_and_deduplicated(self):
        calls = []
        def extract(path, out):
            calls.append(path)
            return {'text': '[00:00:01] 保留原始证据', 'method': 'asr_transcript', 'engine': 'test'}
        jobs = ExtractionJobs(self.store, extract)
        one = jobs.start(self.source['id'])
        two = jobs.start(self.source['id'])
        self.assertEqual(one['id'], two['id'])
        jobs.pending.join()
        self.assertEqual(jobs.latest(self.source['id'])['status'], 'SUCCEEDED')
        self.assertEqual(len(calls), 1)
        self.assertEqual(jobs.start(self.source['id'])['id'], one['id'])
        source = self.store.get_source(self.source['id'])
        self.assertEqual(source['status'], 'READY')
        self.assertIn('保留原始证据', source['segments'][0]['text'])
        pinned = self.store.create_task(self.source['id'], 'lock old evidence')
        replacement = jobs.start(self.source['id'], force=True)
        jobs.pending.join()
        self.assertNotEqual(replacement['id'], one['id'])
        self.assertEqual(len(self.store.get_source(self.source['id'])['versions']), 2)
        self.assertEqual(self.store.get_task(pinned['id'])['source_version_id'], pinned['source_version_id'])

    def test_failure_retains_original_and_can_retry(self):
        def failure(path, out):
            raise RuntimeError('没有音轨')
        jobs = ExtractionJobs(self.store, failure)
        first = jobs.start(self.source['id'])
        jobs.pending.join()
        self.assertEqual(jobs.latest(self.source['id'])['status'], 'FAILED')
        self.assertEqual(self.store.get_source(self.source['id'])['segments'], [])
        self.assertTrue(Path(self.source['path']).exists())
        jobs.extractor = lambda path, out: {'text': 'recovered', 'method': 'ocr'}
        second = jobs.start(self.source['id'])
        jobs.pending.join()
        self.assertNotEqual(first['id'], second['id'])
        self.assertEqual(jobs.latest(self.source['id'])['status'], 'SUCCEEDED')

    def test_empty_output_does_not_become_evidence(self):
        jobs = ExtractionJobs(self.store, lambda path, out: {'text': '', 'method': 'ocr'})
        jobs.start(self.source['id'])
        jobs.pending.join()
        self.assertEqual(jobs.latest(self.source['id'])['status'], 'FAILED')
        self.assertEqual(self.store.get_source(self.source['id'])['status'], 'WAITING_INPUT')

    def test_restart_marks_interrupted_job_retryable(self):
        jobs = ExtractionJobs(self.store, lambda p, o: {})
        with self.store._transaction() as conn:
            conn.execute("INSERT INTO extraction_jobs VALUES('interrupted',?,'RUNNING',NULL,NULL,'x','x')", (self.source['id'],))
        restarted = ExtractionJobs(self.store, lambda p, o: {})
        self.assertEqual(restarted.latest(self.source['id'])['status'], 'FAILED')
        self.assertIn('重启', restarted.latest(self.source['id'])['error'])
