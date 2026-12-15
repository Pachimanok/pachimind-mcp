"""Short, filterable responses for chat use, with the API mocked."""
import json, logging, unittest
from unittest.mock import patch, AsyncMock
from urllib.parse import urlparse, parse_qs
import test_people_mcp as people
import server
logging.disable(logging.CRITICAL)


def person(i, **extra):
    return {'id': f'p{i}', 'path': f'04 Entidades/Personas/p{i}.md', 'title': f'Persona {i}', 'revision': 'r',
            'fields': {'nombre': f'Persona {i}', 'aliases': [], 'organizacion': 'TTG', 'funcion': 'Ventas', 'ambitos': ['Trabajo']},
            'relations': [{'x': 'y'}] * 20, 'history': [{'h': 1}] * 10, 'original_content': 'texto largo ' * 500,
            'possible_duplicates': [{'id': 'p9'}], 'pending_fields': ['telefono'], 'pending_changes': 0,
            'incoming_count': 3, 'outgoing_count': 0, **extra}


class ChatFriendlyTests(people.Helpers):
    def setUp(self):
        super().setUp()
        _, tokens, _ = self.login(write=False)
        self.token = tokens['access_token']

    def test_people_are_short_by_default(self):
        page = {'total': 2, 'page': 1, 'per_page': 20, 'results': [person(1), person(2)]}
        with patch.object(server, 'api', new_callable=AsyncMock, return_value=json.loads(json.dumps(page))):
            short = self.data(self.call(self.token, 'list_people', {}))
        self.assertEqual(short['total'], 2)
        row = short['results'][0]
        self.assertEqual(row['nombre'], 'Persona 1')
        self.assertEqual(row['organizacion'], 'TTG')
        self.assertEqual(row['possible_duplicates'], 1)
        self.assertNotIn('relations', row)
        self.assertNotIn('original_content', row)
        self.assertNotIn('outgoing_count', row)
        self.assertLess(len(json.dumps(short)), len(json.dumps(page)) / 10)
        with patch.object(server, 'api', new_callable=AsyncMock, return_value=json.loads(json.dumps(page))):
            full = self.data(self.call(self.token, 'search_people', {'query': 'persona', 'detail': 'full'}))
        self.assertEqual(full['results'][0]['relations'], page['results'][0]['relations'])

    def test_search_forwards_filters_and_keeps_real_total(self):
        rows = [{'id': 'a', 'title': 'A', 'path': '06 Reuniones/a.md', 'score': 1.0, 'fecha': '2026-12-11', 'estado': 'activo', 'excerpt': 'x'},
                {'id': 'b', 'title': 'B', 'path': '00 Sistema/b.md', 'score': 0.5, 'excerpt': 'y'}]
        with patch.object(server, 'api', new_callable=AsyncMock, return_value={'query': 'sprint', 'total': 12, 'offset': 0, 'results': rows}) as api:
            data = self.data(self.call(self.token, 'search_memory', {
                'query': 'sprint', 'limit': 2, 'tipo': 'reunion', 'proyecto': 'TotalView', 'persona': 'Andrés',
                'desde': '2026-12-01', 'hasta': '2026-12-15', 'area': ' '}))
        url = urlparse(api.call_args.args[0])
        self.assertEqual(url.path, '/search')
        params = {k: v[0] for k, v in parse_qs(url.query).items()}
        self.assertEqual(params, {'q': 'sprint', 'limit': '2', 'offset': '0', 'tipo': 'reunion', 'proyecto': 'TotalView',
                                  'persona': 'Andrés', 'desde': '2026-12-01', 'hasta': '2026-12-15'})
        self.assertEqual([r['id'] for r in data['results']], ['a'])
        self.assertEqual(data['total'], 11)
        self.assertEqual(data['next_offset'], 2)
        self.assertEqual(data['results'][0]['fecha'], '2026-12-11')

    def test_search_rejects_inverted_dates(self):
        with patch.object(server, 'api', new_callable=AsyncMock) as api:
            result = self.call(self.token, 'search_memory', {'query': 'sprint', 'desde': '2026-12-15', 'hasta': '2026-12-01'})
        self.assertTrue(result['isError'])
        api.assert_not_called()

    def test_project_memory_is_short_and_hides_completed(self):
        memory = {'project_id': 'proj', 'title': 'TotalView', 'for_ai': True, 'warnings': [], 'sources': [
            {'id': 'proj', 'tipo': 'proyecto', 'estado': 'activo', 'content': 'P' * 2000},
            {'id': 'm1', 'tipo': 'reunion', 'estado': None, 'content': 'R' * 2000},
            {'id': 't1', 'tipo': 'accion', 'estado': 'completado', 'content': 'hecha'},
            {'id': 't2', 'tipo': 'accion', 'estado': 'pendiente', 'content': 'falta'}]}
        note = {'id': 'proj', 'path': '05 Proyectos/proj.md', 'metadata': {'ia_permiso': 'allow', 'ia_indexar': True}}
        async def fake(path, *args, **kwargs):
            return json.loads(json.dumps(note if path.startswith('/notes/') else memory))
        with patch.object(server, 'api', side_effect=fake):
            short = self.data(self.call(self.token, 'project_memory', {'project_id': 'proj'}))
            self.assertEqual([s['id'] for s in short['sources']], ['proj', 'm1', 't2'])
            self.assertEqual(short['hidden_completed'], 1)
            self.assertEqual(len(short['sources'][1]['excerpt']), 300)
            self.assertTrue(short['sources'][1]['truncated'])
            full = self.data(self.call(self.token, 'project_memory', {'project_id': 'proj', 'include_completed': True, 'detail': 'full'}))
            self.assertEqual(len(full['sources']), 4)
            self.assertEqual(len(full['sources'][1]['excerpt']), 1500)
            actions = self.data(self.call(self.token, 'project_memory', {'project_id': 'proj', 'tipo': 'accion'}))
            self.assertEqual([s['id'] for s in actions['sources']], ['proj', 't2'])


if __name__ == '__main__':
    unittest.main()
