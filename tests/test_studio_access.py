# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (c) 2026 Clint and Liz DuBois. See LICENSE and NOTICE.md.
import base64
import json
import os
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tools'),str(ROOT/'api')]
import azure.functions as func
import studio_access as access
import studio_api as api

KEY='11111111-1111-4111-8111-111111111111'
PHOTO='22222222-2222-4222-8222-222222222222'
SECRET='m'*40
URL='https://blog.example/api/access-session'

def req(method='GET',headers=None,body=None,params=None,route=None):
    return func.HttpRequest(method,'https://studio.example/api/x',headers=headers or {},
                            body=json.dumps(body).encode() if body is not None else b'',params=params or {},route_params=route or {})

def reply(status=200,data=None):
    r=MagicMock();r.ok=status<400;r.status_code=status;r.json.return_value=data if data is not None else {}
    return r

class Base(unittest.TestCase):
    def setUp(self):
        for name in ('STUDIO_ACCESS_URL','STUDIO_MEDIA_SECRET','STUDIO_EDITOR_ROLES'):os.environ.pop(name,None)
        access._ROLE_CACHE.clear()

    def on(self):
        os.environ['STUDIO_ACCESS_URL']=URL;os.environ['STUDIO_MEDIA_SECRET']=SECRET

class RosterSignIn(Base):
    def test_off_without_the_url_even_with_a_token(self):
        with patch.object(access.requests,'get') as get:
            self.assertFalse(api.permitted(req(headers={'x-member-session':'tok'})))
            get.assert_not_called()

    def test_editor_role_is_accepted_and_asked_of_the_site_with_the_token(self):
        self.on()
        with patch.object(access.requests,'get',return_value=reply(200,{'role':'blog-admin'})) as get:
            self.assertTrue(api.permitted(req(headers={'x-member-session':'tok'})))
            self.assertEqual(get.call_args.kwargs['headers'],{'X-Member-Session':'tok'})
            self.assertEqual(get.call_args.args[0],URL)

    def test_family_role_and_signed_out_are_refused(self):
        self.on()
        with patch.object(access.requests,'get',return_value=reply(200,{'role':'family'})):
            self.assertFalse(api.permitted(req(headers={'x-member-session':'tok'})))
        with patch.object(access.requests,'get',return_value=reply(200,{'role':None})):
            self.assertFalse(api.permitted(req(headers={'x-member-session':'tok2'})))
        self.assertFalse(api.permitted(req()))

    def test_site_down_fails_closed_and_is_not_cached(self):
        self.on()
        with patch.object(access.requests,'get',side_effect=access.requests.ConnectionError()):
            self.assertFalse(api.permitted(req(headers={'x-member-session':'tok'})))
        with patch.object(access.requests,'get',return_value=reply(200,{'role':'site-admin'})):
            self.assertTrue(api.permitted(req(headers={'x-member-session':'tok'})))

    def test_answer_is_cached_briefly(self):
        self.on()
        with patch.object(access.requests,'get',return_value=reply(200,{'role':'blog-admin'})) as get:
            for _ in range(3):api.permitted(req(headers={'x-member-session':'tok'}))
            self.assertEqual(get.call_count,1)

    def test_azure_editor_still_works_without_any_setting(self):
        principal=base64.b64encode(json.dumps({'identityProvider':'aad','userRoles':['studio_editor']}).encode()).decode()
        self.assertTrue(api.permitted(req(headers={'x-ms-client-principal':principal})))

    def test_roles_are_configurable(self):
        self.on();os.environ['STUDIO_EDITOR_ROLES']='site-admin'
        with patch.object(access.requests,'get',return_value=reply(200,{'role':'blog-admin'})):
            self.assertFalse(api.permitted(req(headers={'x-member-session':'tok'})))

class MediaTokens(Base):
    def test_token_round_trip_and_limits(self):
        self.on()
        token=access.make_token(KEY,PHOTO,'')
        self.assertTrue(access.valid_token(KEY,PHOTO,'',token))
        self.assertFalse(access.valid_token(KEY,PHOTO,'thumbnail',token))
        self.assertFalse(access.valid_token(KEY,KEY,'',token))
        self.assertFalse(access.valid_token(KEY,PHOTO,'',token[:-1]+('0' if token[-1]!='0' else '1')))
        self.assertFalse(access.valid_token(KEY,PHOTO,'',token,now=time.time()+access.MEDIA_TOKEN_SECONDS+10))
        for junk in (None,'','abc','1.2','x.y'):self.assertFalse(access.valid_token(KEY,PHOTO,'',junk))

    def test_no_secret_means_no_tokens(self):
        os.environ['STUDIO_MEDIA_SECRET']='short'
        self.assertIsNone(access.make_token(KEY,PHOTO,''))
        self.assertFalse(access.valid_token(KEY,PHOTO,'','1.'+'0'*32))
        text=json.dumps({'src':f'/api/story-media/{KEY}/{PHOTO}'})
        self.assertEqual(access.sign_text(text),text)

    def draft(self):
        src=f'/api/story-media/{KEY}/{PHOTO}';thumb=src+'/thumbnail'
        return {'id':KEY,'cover':src,'html':f'<p><img src="{src}"><img src="{thumb}"></p>',
                'photos':[{'id':PHOTO,'src':src,'thumbnail':thumb}]}

    def test_responses_sign_every_photo_address_once_and_stored_text_comes_back_clean(self):
        self.on()
        draft=self.draft()
        body=api.response(draft).get_body().decode()
        self.assertEqual(body.count('?m='),5)   # cover, two in the html, photo src and thumbnail
        self.assertEqual(access.sign_text(body),body)   # never signed twice
        back=access.strip_tokens(json.loads(body))
        self.assertEqual(back,draft)

    def test_saved_draft_never_contains_a_token(self):
        self.on()
        signed=json.loads(api.response(self.draft()).get_body())
        asset={'id':PHOTO,'src':f'/api/story-media/{KEY}/{PHOTO}','name':'p.jpg','caption':''}
        payload={'title':'T','date':'2026-10-07','summary':'','html':signed['html'],'cover':signed['cover'],
                 'photos':[{**asset,'used':True,'thumbnail':signed['photos'][0]['thumbnail']}]}
        saved=api.checked_draft(access.strip_tokens(payload),KEY,{'photos':[asset]})
        self.assertNotIn('?m=',json.dumps(saved))

    def test_media_accepts_a_valid_token_without_a_session_and_refuses_otherwise(self):
        self.on()
        token=access.make_token(KEY,PHOTO,'thumbnail')
        blob=MagicMock();blob.get_blob_client.return_value.download_blob.return_value.readall.return_value=b'jpegbytes'
        route={'draft':KEY,'photo':PHOTO,'variant':'thumbnail'}
        with patch.object(api,'storage',return_value=blob):
            ok=api.handle_media(req(params={'m':token},route=route))
            self.assertEqual((ok.status_code,ok.get_body()),(200,b'jpegbytes'))
            self.assertEqual(api.handle_media(req(route=route)).status_code,403)
            self.assertEqual(api.handle_media(req(params={'m':token},route={**route,'variant':None})).status_code,403)
            self.assertEqual(api.handle_media(req(params={'m':'1.'+'0'*32},route=route)).status_code,403)

    def test_media_with_a_bad_address_is_refused_not_an_error(self):
        self.assertEqual(api.handle_media(req(route={'draft':'x','photo':PHOTO})).status_code,403)

class SignInProxy(Base):
    def test_not_set_up(self):
        self.assertEqual(json.loads(api.handle_signin(req()).get_body())['emailSignIn'],False)
        self.assertEqual(api.handle_signin(req('POST',body={'action':'start','email':'a@b.co'})).status_code,503)

    def test_only_known_actions_and_fields_are_forwarded(self):
        self.on()
        with patch.object(access.requests,'post',return_value=reply(200,{'ok':True})) as post:
            r=api.handle_signin(req('POST',body={'action':'start','email':'a@b.co','extra':'x','code':5}))
            self.assertEqual(r.status_code,200)
            self.assertEqual(post.call_args.kwargs['json'],{'action':'start','email':'a@b.co'})
            self.assertEqual(api.handle_signin(req('POST',body={'action':'role','email':'a@b.co'})).status_code,400)
            self.assertEqual(api.handle_signin(req('POST',body=['x'])).status_code,400)

    def test_verify_passes_the_token_back_and_site_errors_pass_through(self):
        self.on()
        with patch.object(access.requests,'post',return_value=reply(200,{'ok':True,'token':'T.S','expires':1})):
            data=json.loads(api.handle_signin(req('POST',body={'action':'verify','email':'a@b.co','code':'123456'})).get_body())
            self.assertEqual(data['token'],'T.S')
        with patch.object(access.requests,'post',return_value=reply(400,{'error':'That code did not work.'})):
            r=api.handle_signin(req('POST',body={'action':'verify','email':'a@b.co','code':'000000'}))
            self.assertEqual(r.status_code,400)
        with patch.object(access.requests,'post',side_effect=access.requests.ConnectionError()):
            self.assertEqual(api.handle_signin(req('POST',body={'action':'start','email':'a@b.co'})).status_code,503)

    def test_me_reports_whether_the_person_may_edit(self):
        self.on()
        with patch.object(access.requests,'get',return_value=reply(200,{'email':'l@x.co','role':'blog-admin','label':'Blog admin','emailSignIn':True})):
            data=json.loads(api.handle_signin(req(headers={'x-member-session':'tok'})).get_body())
            self.assertEqual((data['editor'],data['email']),(True,'l@x.co'))
        with patch.object(access.requests,'get',return_value=reply(200,{'email':'f@x.co','role':'family','emailSignIn':True})):
            self.assertFalse(json.loads(api.handle_signin(req(headers={'x-member-session':'tok'})).get_body())['editor'])

    def test_signout_forgets_the_cached_answer(self):
        self.on()
        with patch.object(access.requests,'get',return_value=reply(200,{'role':'blog-admin'})):
            self.assertTrue(api.permitted(req(headers={'x-member-session':'tok'})))
        with patch.object(access.requests,'post',return_value=reply(200,{'ok':True})):
            api.handle_signin(req('POST',headers={'x-member-session':'tok'},body={'action':'signout'}))
        with patch.object(access.requests,'get',return_value=reply(200,{'role':None})):
            self.assertFalse(api.permitted(req(headers={'x-member-session':'tok'})))

if __name__=='__main__':unittest.main()
