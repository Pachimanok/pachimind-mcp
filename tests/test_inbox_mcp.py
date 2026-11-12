"""Inbox queries expose only IA-permitted pending drafts; no writes or consent upgrades."""
import os,json,unittest
from unittest.mock import AsyncMock,patch
from urllib.parse import urlparse
import httpx
from test_people_mcp import Helpers
import server

def draft(i=0,**metadata):
    return {'id':'inbox-'+str(i),'title':'Borrador '+str(i),'path':'01 Inbox/Desde IA/demo-'+str(i)+'.md',
            'metadata':{'estado':'borrador','tipo':'nota','area':'Laboral','ia_permiso':'allow','ia_indexar':True,
                        'ia_editar':False,'sensibilidad':'normal',**metadata},
            'content':'Fuente completa: áéíóú.\n'+('Texto sin cambios.\n'*1700),'revision':'a'*64}

class InboxToolTests(Helpers):
    def readonly(self):return self.login(write=False,scopes=['pachimind:read'])[1]['access_token']
    def test_discovery_is_readonly_and_uses_existing_read_scope(self):
        token=self.readonly();items=self.rpc(token,'tools/list').json()['result']['tools']
        for name in ['list_inbox','read_inbox_note']:
            item=next(t for t in items if t['name']==name)
            self.assertTrue(item['annotations']['readOnlyHint']);self.assertFalse(item['annotations']['destructiveHint'])
            self.assertEqual(item['securitySchemes'],[{'type':'oauth2','scopes':['pachimind:read']}])
            self.assertEqual(item['_meta']['securitySchemes'],item['securitySchemes'])
            self.assertIn(name,self.c.get('/mcp-health').json()['capabilities'])
    def test_pending_pagination_is_metadata_only_and_not_limited_to_inbox_folder(self):
        token=self.readonly();first=draft(0);second=draft(1);second['path']='07 Conocimiento/Contexto/demo.md'
        with patch.object(server,'api',new_callable=AsyncMock,return_value={'total':3,'results':[first,second]}) as api:
            data=self.data(self.call(token,'list_inbox',{'page':1,'per_page':2}))
            self.assertEqual(data['count'],2);self.assertEqual(data['total_visible'],3);self.assertEqual(data['next_page'],2)
            self.assertEqual([n['id'] for n in data['results']],['inbox-0','inbox-1'])
            self.assertNotIn('content',data['results'][0]);self.assertNotIn('Fuente completa',json.dumps(data))
            api.assert_awaited_once_with('/notes?estado=borrador&per_page=2&page=1',read=True)
            api.return_value={'total':3,'results':[draft(2)]}
            self.assertIsNone(self.data(self.call(token,'list_inbox',{'page':2,'per_page':2}))['next_page'])
    def test_empty_result_does_not_claim_the_owner_inbox_is_empty(self):
        with patch.object(server,'api',new_callable=AsyncMock,return_value={'total':0,'results':[]}):
            data=self.data(self.call(self.readonly(),'list_inbox',{}))
            self.assertEqual(data['total_visible'],0);self.assertEqual(data['results'],[]);self.assertIsNone(data['next_page'])
            self.assertIn('restringidos',data['scope_note'])
    def test_read_reassembles_full_original_with_revision_and_no_writes(self):
        token=self.readonly();note=draft();offset=0;parts=[]
        with patch.object(server,'api',new_callable=AsyncMock,return_value=note) as api:
            while True:
                data=self.data(self.call(token,'read_inbox_note',{'note_id':note['id'],'offset':offset,'limit':12000}))
                parts.append(data['content']);self.assertEqual(data['revision'],note['revision']);self.assertEqual(data['path'],note['path'])
                self.assertEqual(data['total_characters'],len(note['content']))
                if data['next_offset'] is None:break
                offset=data['next_offset']
            self.assertEqual(''.join(parts),note['content'])
            self.assertTrue(all(c.args==('/notes/inbox-0',) and not c.kwargs for c in api.await_args_list))
    def test_restricted_or_nonpending_notes_cannot_leak_through_inbox_tools(self):
        token=self.readonly();cases=[draft(ia_permiso='deny'),draft(ia_permiso='summary_only'),draft(ia_indexar=False),draft(sensibilidad='privado'),draft(sensibilidad='secreto'),draft(estado='activo'),draft(estado='archivado')]
        reserved=draft();reserved['path']='00 Sistema/demo.md';cases.append(reserved)
        for note in cases:
            note.update(title='DO NOT LEAK',content='DO NOT LEAK')
            with self.subTest(metadata=note['metadata'],path=note['path']):
                with patch.object(server,'api',new_callable=AsyncMock,return_value=note):
                    result=self.call(token,'read_inbox_note',{'note_id':note['id']});self.assertTrue(result['isError']);self.assertNotIn('DO NOT LEAK',json.dumps(result))
                with patch.object(server,'api',new_callable=AsyncMock,return_value={'total':1,'results':[note]}):
                    result=self.data(self.call(token,'list_inbox',{}));self.assertEqual(result['results'],[]);self.assertIsNone(result['total_visible']);self.assertNotIn('DO NOT LEAK',json.dumps(result))
    def test_invalid_ranges_do_not_reach_api(self):
        token=self.readonly()
        with patch.object(server,'api',new_callable=AsyncMock) as api:
            for name,args in [('list_inbox',{'page':0}),('list_inbox',{'per_page':0}),('list_inbox',{'per_page':51}),('read_inbox_note',{'note_id':'x','offset':-1}),('read_inbox_note',{'note_id':'x','limit':20001})]:
                self.assertTrue(self.call(token,name,args)['isError'])
            api.assert_not_called()
    def test_missing_auth_cannot_reach_api(self):
        with patch.object(server,'api',new_callable=AsyncMock) as api:
            for name,args in [('list_inbox',{}),('read_inbox_note',{'note_id':'x'})]:
                self.assertEqual(self.rpc('invalid','tools/call',{'name':name,'arguments':args}).status_code,401)
            api.assert_not_called()

@unittest.skipUnless(os.environ.get('PACHIMIND_TEST_API_URL'),'Use a loopback inbox synthetic API for integration')
class InboxAPIIntegrationTests(Helpers):
    def setUp(self):
        super().setUp();address=os.environ['PACHIMIND_TEST_API_URL']
        self.assertIn(urlparse(address).hostname,{'localhost','127.0.0.1'})
        self.marker=httpx.get(address+'/health/preview',trust_env=False).json();self.assertEqual(self.marker.get('fixture'),'mcp-inbox-demo')
        self.old_api=server.API;server.API=address;self.address=address
        self.token=self.login(write=False,scopes=['pachimind:read'])[1]['access_token']
    def tearDown(self):
        server.API=self.old_api;super().tearDown()
    def test_real_oauth_and_api_pagination_permissions_full_read_and_no_note_changes(self):
        rows=[];page=1
        while True:
            data=self.data(self.call(self.token,'list_inbox',{'page':page,'per_page':2}));rows.extend(data['results'])
            self.assertEqual(data['total_visible'],len(self.marker['visible_ids']))
            if data['next_page'] is None:break
            page=data['next_page']
        self.assertEqual(set(n['id'] for n in rows),set(self.marker['visible_ids']))
        self.assertEqual(len(rows),len(set(n['id'] for n in rows)))
        long_id=self.marker['long_id'];parts=[];offset=0
        while True:
            result=self.data(self.call(self.token,'read_inbox_note',{'note_id':long_id,'offset':offset,'limit':12000}));parts.append(result['content'])
            if result['next_offset'] is None:break
            offset=result['next_offset']
        source=httpx.get(self.address+'/notes/'+long_id,headers={'X-API-Key':'test-personal','X-PachiMind-Actor':'assistant'},trust_env=False).json()
        self.assertEqual(''.join(parts),source['content'])
        for note_id in self.marker['blocked_ids']+self.marker['nonpending_ids']:
            result=self.call(self.token,'read_inbox_note',{'note_id':note_id});self.assertTrue(result['isError']);self.assertNotIn('DO NOT LEAK',json.dumps(result))
        after=httpx.get(self.address+'/health/preview',trust_env=False).json()
        self.assertEqual(after['source_hash'],self.marker['source_hash'])

class InboxClassificationToolTests(Helpers):
    def args(self):
        return {'note_id':'draft-1','revision':'a'*64,'request_id':'a2d44120-c5ef-4484-acb2-551cb0ae7a1f',
                'classification':{'title':'Una nota','tipo':'recurso','area':'Laboral','tags':['demo']}}
    def test_proposal_is_discoverable_write_scoped_but_does_not_edit_original(self):
        token=self.login()[1]['access_token'];args=self.args()
        item=next(t for t in self.rpc(token,'tools/list').json()['result']['tools'] if t['name']=='propose_inbox_classification')
        self.assertFalse(item['annotations']['readOnlyHint']);self.assertFalse(item['annotations']['destructiveHint'])
        self.assertEqual(item['securitySchemes'],[{'type':'oauth2','scopes':['pachimind:read','pachimind:write']}])
        self.assertIn('ia_editar=false',item['description'])
        with patch.object(server,'api',new_callable=AsyncMock,return_value={'proposal':{'state':'pending'}}) as api:
            result=self.data(self.call(token,'propose_inbox_classification',args))
            self.assertEqual(result['proposal']['state'],'pending')
            body=api.call_args.args[2];self.assertEqual(body['revision'],args['revision'])
            self.assertEqual(body['request_id'],args['request_id']);self.assertIsNone(body['classification']['content'])
            self.assertEqual(api.call_args.args[:2],('/inbox/draft-1/classification','POST'))
            self.assertNotIn('ia_editar',body);self.assertEqual(api.await_count,1)
    def test_readonly_challenges_and_invalid_input_never_reaches_api(self):
        read=self.login(write=False,scopes=['pachimind:read'])[1]['access_token']
        with patch.object(server,'api',new_callable=AsyncMock) as api:
            self.challenge(self.rpc(read,'tools/call',{'name':'propose_inbox_classification','arguments':self.args()}))
            api.assert_not_called()
        token=self.login()[1]['access_token']
        with patch.object(server,'api',new_callable=AsyncMock) as api:
            for changes in [{'request_id':'bad'},{'revision':'bad'},
                            {'classification':{**self.args()['classification'],'tipo':'accion'}}]:
                self.assertTrue(self.call(token,'propose_inbox_classification',{**self.args(),**changes})['isError'])
            api.assert_not_called()

@unittest.skipUnless(os.environ.get('PACHIMIND_CLASSIFICATION_TEST_API_URL'),'Use a synthetic classification API for integration')
class InboxClassificationIntegrationTests(Helpers):
    def test_real_api_oauth_proposal_owner_approval_and_protected_original(self):
        from uuid import uuid4
        address=os.environ['PACHIMIND_CLASSIFICATION_TEST_API_URL']
        self.assertIn(urlparse(address).hostname,{'localhost','127.0.0.1'})
        marker=httpx.get(address+'/health/inbox-access-preview',trust_env=False).json()
        self.assertTrue(marker.get('synthetic'));note_id=marker['ids']['immutable']
        owner=httpx.Client(base_url=address,headers={'X-API-Key':'test-personal'},trust_env=False)
        state=owner.get('/human/inbox-access/'+note_id).json()
        if not state['available_to_ai']:
            response=owner.post('/human/inbox-access/'+note_id,json={'request_id':str(uuid4()),'revision':state['revision'],
                'action':'enable','confirmed':True,'authorized_fields':list(state['actions']['enable']['changes'])})
            self.assertEqual(response.status_code,200,response.text)
        original_api=server.API;server.API=address
        try:
            readonly=self.login(write=False,scopes=['pachimind:read'])[1]['access_token']
            source=self.data(self.call(readonly,'read_inbox_note',{'note_id':note_id}))
            self.assertFalse(source['metadata']['ia_editar']);self.assertTrue(source['metadata']['fuente_inmutable'])
            args={'note_id':note_id,'revision':source['revision'],'request_id':str(uuid4()),
                  'classification':{'title':'Recurso sintético','tipo':'recurso','area':'Personal','content':'Síntesis sintética separada.'}}
            self.challenge(self.rpc(readonly,'tools/call',{'name':'propose_inbox_classification','arguments':args}))
            self.assertIsNone(owner.get('/inbox/'+note_id+'/classification').json()['proposal'])
            token=self.login()[1]['access_token']
            proposal=self.data(self.call(token,'propose_inbox_classification',args))
            self.assertEqual(proposal['proposal']['state'],'pending')
            self.assertEqual(owner.get('/notes/'+note_id).json()['metadata']['estado'],'borrador')
            self.assertEqual(self.data(self.call(token,'propose_inbox_classification',args)),proposal)
            decision={'request_id':str(uuid4()),'revision':proposal['revision'],'decision':'approve','confirmed':True}
            response=owner.post('/human/inbox-classification/'+note_id+'/decision',headers={'X-PachiMind-Actor':'assistant'},json=decision)
            self.assertEqual(response.status_code,403)
            response=owner.post('/human/inbox-classification/'+note_id+'/decision',json=decision)
            self.assertEqual(response.status_code,200,response.text);derived=response.json()['derived_id']
            self.assertEqual(self.data(self.call(readonly,'read_note',{'note_id':derived}))['content'],'Síntesis sintética separada.')
            self.assertEqual(owner.get('/notes/'+note_id).json()['metadata']['estado'],'archivado')
            self.assertEqual(owner.get('/health/inbox-access-preview').json()['hashes'],marker['hashes'])
            state=owner.get('/human/inbox-access/'+note_id).json()
            response=owner.post('/human/inbox-access/'+note_id,json={'request_id':str(uuid4()),'revision':state['revision'],
                'action':'revoke','confirmed':True,'authorized_fields':list(state['actions']['revoke']['changes'])})
            self.assertEqual(response.status_code,200,response.text)
            self.assertTrue(self.call(readonly,'read_note',{'note_id':derived})['isError'])
        finally:server.API=original_api;owner.close()
