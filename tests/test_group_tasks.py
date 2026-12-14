"""Folder task memberships, frozen evidence and backward-compatible API."""
import json
import tempfile
import unittest
from pathlib import Path

from distill import Store
from test_core import valid_result
import test_http


class GroupTasksTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = Store(self.temp.name)
        self.a = self.store.import_text('第一份', 'alpha evidence first')
        self.b = self.store.import_text('第二份', 'beta evidence second')

    def tearDown(self):
        self.temp.cleanup()

    def create(self, **kwargs):
        return self.store.create_task(purpose='综合方法', source_ids=[self.a['id'], self.b['id'], self.a['id']], title='课程文件夹', **kwargs)

    def test_membership_dedup_and_versions_frozen_across_all_sources(self):
        task = self.create()
        self.assertEqual(task['source_ids'], [self.a['id'], self.b['id']])
        self.assertEqual(len(task['segments']), 2)
        self.store.add_transcript(self.b['id'], 'new second text', 'manual_transcript')
        refreshed = self.store.get_task(task['id'])
        self.assertEqual(refreshed['segments'], task['segments'])
        packet = self.store.task_packet(task['id'])
        self.assertIn('第二份', packet)
        self.assertIn('beta evidence second', packet)
        self.assertEqual(refreshed['sources'][1]['source_version']['version'], 1)

    def test_wait_all_then_pin_atomically_and_block_packet_submission(self):
        path = Path(self.temp.name) / 'image.png'
        path.write_bytes(b'fixture')
        media = self.store.import_file(path)
        task = self.store.create_task(purpose='combined', source_ids=[self.a['id'], media['id']], title='等待')
        self.assertEqual(task['status'], 'WAITING_INPUT')
        self.assertEqual(task['pending_source_ids'], [media['id']])
        self.assertEqual(task['segments'], [])
        with self.assertRaises(ValueError):
            self.store.task_packet(task['id'])
        with self.assertRaises(ValueError):
            self.store.submit_result(task['id'], valid_result(self.a['segments'][0]))
        self.store.add_transcript(self.a['id'], 'revised before ready', 'manual_transcript')
        self.store.add_transcript(media['id'], 'image words', 'ocr')
        task = self.store.list_tasks()[0]
        self.assertEqual(task['status'], 'WAITING_RESULT')
        self.assertEqual(task['sources'][0]['source_version']['version'], 2)
        self.assertEqual(task['pending_source_ids'], [])
        reopened = Store(self.temp.name).get_task(task['id'])
        self.assertEqual(reopened['segments'], task['segments'])

    def test_cross_source_quotes_export_and_reject_unrelated_source(self):
        task = self.create()
        result = valid_result(task['segments'][1])
        result['cards'].append(valid_result(task['segments'][0])['cards'][0])
        self.store.submit_result(task['id'], result)
        self.store.review_task(task['id'], 'approve', 'checked')
        manifest = self.store.export_task(task['id'])
        self.assertEqual(manifest['source_ids'], task['source_ids'])
        self.assertEqual(len(manifest['sources']), 2)
        text = (Path(manifest['path']) / 'knowledge.md').read_text()
        for source in [self.a, self.b]:
            self.assertIn(source['title'], text)
            self.assertIn(source['sha256'], text)
        unrelated = self.store.import_text('unrelated', 'outside evidence')
        other_task = self.create()
        with self.assertRaises(ValueError):
            self.store.submit_result(other_task['id'], valid_result(unrelated['segments'][0]))

    def test_creation_key_retry_is_idempotent_and_conflict_rejected(self):
        task = self.create(creation_key='folder-one')
        again = self.create(creation_key='folder-one')
        self.assertEqual(task['id'], again['id'])
        self.assertEqual(len(self.store.list_tasks()), 1)
        with self.assertRaises(ValueError):
            self.store.create_task(purpose='changed', source_ids=task['source_ids'], title='课程文件夹', creation_key='folder-one')

    def test_old_single_task_migration_preserves_pin(self):
        task = self.store.create_task(self.a['id'], 'old')
        with self.store._transaction() as conn:
            conn.execute('DELETE FROM task_sources')
            conn.execute('UPDATE tasks SET title=NULL')
        migrated = Store(self.temp.name).get_task(task['id'])
        self.assertEqual(migrated['source_ids'], [self.a['id']])
        self.assertEqual(migrated['source_version_id'], task['source_version_id'])
        self.assertEqual(len(migrated['segments']), 1)


class GroupHTTPTests(unittest.TestCase):
    setUp = test_http.HTTPTests.setUp
    tearDown = test_http.HTTPTests.tearDown
    request = test_http.HTTPTests.request

    def test_group_api_pending_and_retry(self):
        source = self.server.store.import_text('first', 'first text')
        path = Path(self.tmp.name) / 'waiting.png'
        path.write_bytes(b'fixture')
        pending = self.server.store.import_file(path)
        payload = {'source_ids': [source['id'], pending['id']], 'title': 'folder', 'purpose': 'combined', 'creation_key': 'api-retry'}
        status, raw, _ = self.request('/api/tasks', payload)
        self.assertEqual(status, 200)
        task = json.loads(raw)
        self.assertEqual(task['status'], 'WAITING_INPUT')
        self.assertEqual(self.request('/api/tasks/%s/packet' % task['id'])[0], 400)
        again = json.loads(self.request('/api/tasks', payload)[1])
        self.assertEqual(task['id'], again['id'])
        self.server.store.add_transcript(pending['id'], 'OCR evidence', 'ocr')
        ready = json.loads(self.request('/api/tasks/%s' % task['id'])[1])
        self.assertEqual(ready['status'], 'WAITING_RESULT')
        self.assertEqual(self.request('/api/tasks/%s/packet' % task['id'])[0], 200)
