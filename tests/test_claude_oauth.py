"""Claude web DCR uses one exact HTTPS callback; PKCE and consent still apply."""
from unittest.mock import patch,AsyncMock
from test_people_mcp import Helpers
from auth import CLAUDE_CALLBACK,SCOPES
import server

class ClaudeOAuthTests(Helpers):
    def test_claude_callback_full_pkce_flow_read_and_explicit_write(self):
        old=server.provider.development;server.provider.development=False
        try:
            client,read,_=self.login(write=False,scopes=['pachimind:read'],redirect_uri=CLAUDE_CALLBACK)
            self.assertEqual(read['scope'],'pachimind:read')
            with patch.object(server,'api',new_callable=AsyncMock) as api:
                response=self.rpc(read['access_token'],'tools/call',{'name':'create_note','arguments':{'title':'Not authorized','content':'Synthetic'}})
                self.challenge(response);api.assert_not_called()
            _,accepted,_=self.login(write=True,client=client,scopes=SCOPES,redirect_uri=CLAUDE_CALLBACK)
            self.assertEqual(accepted['scope'].split(),SCOPES)
        finally:server.provider.development=old

    def test_claude_callback_rejects_similar_domains_paths_queries_and_ports(self):
        old=server.provider.development;server.provider.development=False
        try:
            bad=['http://claude.ai/api/mcp/auth_callback','https://claude.ai.evil.example/api/mcp/auth_callback',
                 'https://evil.example/claude.ai/api/mcp/auth_callback','https://user@claude.ai/api/mcp/auth_callback',
                 'https://claude.ai:444/api/mcp/auth_callback','https://claude.ai/api/mcp/auth_callback/',
                 'https://claude.ai/api/mcp/auth_callback?redirect=evil','https://claude.ai/api/mcp/auth_callback#fragment',
                 'https://claude.ai/callback','https://sub.claude.ai/api/mcp/auth_callback']
            for uri in bad:
                with self.subTest(uri=uri):
                    response=self.c.post('/register',json={'redirect_uris':[uri],'token_endpoint_auth_method':'none','grant_types':['authorization_code','refresh_token'],'response_types':['code']})
                    self.assertEqual(response.status_code,400)
                    self.assertEqual(response.json()['error'],'invalid_redirect_uri')
        finally:server.provider.development=old

    def test_write_opt_in_hint_only_changes_initial_request_not_actual_grants(self):
        from urllib.request import parse_http_list,parse_keqv_list
        def scopes(headers=None):
            response=self.c.post('/mcp',headers=headers or {})
            self.assertEqual(response.status_code,401)
            values=parse_keqv_list(parse_http_list(response.headers['www-authenticate'].split(' ',1)[1]))
            return values['scope'].split()
        self.assertEqual(scopes(),['pachimind:read'])
        self.assertEqual(scopes({'X-PachiMind-Request-Write':'false'}),['pachimind:read'])
        self.assertEqual(scopes({'X-PachiMind-Request-Write':'yes'}),['pachimind:read'])
        requested=scopes({'X-PachiMind-Request-Write':'true'});self.assertEqual(requested,SCOPES)
        old=server.provider.development;server.provider.development=False
        try:
            client,verifier,form=self.begin(scopes=requested,redirect_uri=CLAUDE_CALLBACK)
            page=self.c.get('/mcp-login',params={'request':form['request']}).text
            self.assertIn('name="write"',page);self.assertNotIn('name="write" value="yes" checked',page)
            _,read,_=self.login(write=False,client=client,scopes=requested,redirect_uri=CLAUDE_CALLBACK)
            self.assertEqual(read['scope'],'pachimind:read')
            with patch.object(server,'api',new_callable=AsyncMock) as api:
                result=self.c.post('/mcp',headers={'Accept':'application/json, text/event-stream','Authorization':'Bearer '+read['access_token'],'X-PachiMind-Request-Write':'true'},json={'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'create_note','arguments':{'title':'Not authorized','content':'Synthetic'}}})
                self.challenge(result);api.assert_not_called()
            _,accepted,_=self.login(write=True,client=client,scopes=requested,redirect_uri=CLAUDE_CALLBACK)
            self.assertEqual(accepted['scope'].split(),SCOPES)
        finally:server.provider.development=old

    def test_connector_hint_does_not_upgrade_read_only_registered_client(self):
        old=server.provider.development;server.provider.development=False
        try:
            response=self.c.post('/register',json={'client_name':'Claude read-only synthetic','redirect_uris':[CLAUDE_CALLBACK],
                'token_endpoint_auth_method':'none','grant_types':['authorization_code','refresh_token'],'response_types':['code'],'scope':'pachimind:read'})
            self.assertEqual(response.status_code,201)
            client=response.json()['client_id']
            import base64,hashlib,secrets
            verifier=secrets.token_urlsafe(48);challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
            response=self.c.get('/authorize',headers={'X-PachiMind-Request-Write':'true'},params={'client_id':client,'redirect_uri':CLAUDE_CALLBACK,'response_type':'code','code_challenge':challenge,'code_challenge_method':'S256','scope':' '.join(SCOPES),'resource':server.ISSUER+'/mcp'},follow_redirects=False)
            self.assertIn(response.status_code,[302,303,307,400])
            if response.status_code in [302,303,307]:
                self.assertIn('error=invalid_scope',response.headers['location'])
            else:self.assertEqual(response.json()['error'],'invalid_scope')
            registered=self.old.get('client',client);self.assertEqual(registered['scope'],'pachimind:read')
        finally:server.provider.development=old
