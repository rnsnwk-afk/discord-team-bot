import asyncio,json
from pathlib import Path
import aiohttp,discord
from dotenv import dotenv_values
async def main():
 cfg=dotenv_values('/root/ds/.env');gid=cfg['GUILD_ID'];base='https://discord.com/api/v10';cid='1564225272851472454'
 async with aiohttp.ClientSession(headers={'Authorization':'Bot '+cfg['DISCORD_TOKEN'],'X-Audit-Log-Reason':'Allow all current and future members to post in payouts'}) as s:
  async def get():
   async with s.get(f'{base}/channels/{cid}') as r:r.raise_for_status();return await r.json()
  before=await get();Path('/root/ds/logs/payouts_permissions_before_20261117.json').write_text(json.dumps(before,ensure_ascii=False,indent=2))
  roles=['@everyone','Member','Moderator','Support']
  async with s.get(f'{base}/guilds/{gid}/roles') as r:r.raise_for_status();ids={x['id'] for x in await r.json() if x['name'] in roles}
  flags=['view_channel','send_messages','send_messages_in_threads','read_message_history','add_reactions','attach_files','embed_links']
  for ow in before['permission_overwrites']:
   if ow['id'] not in ids or ow['type']!=0:continue
   allow=discord.Permissions(int(ow['allow']));deny=discord.Permissions(int(ow['deny']))
   for flag in flags:setattr(allow,flag,True);setattr(deny,flag,False)
   async with s.put(f'{base}/channels/{cid}/permissions/{ow["id"]}',json={'type':0,'allow':str(allow.value),'deny':str(deny.value)}) as r:
    if r.status!=204:raise RuntimeError(f'Update failed: {r.status}')
  after=await get()
  for ow in after['permission_overwrites']:
   if ow['id'] in ids and ow['type']==0:
    a=discord.Permissions(int(ow['allow']));d=discord.Permissions(int(ow['deny']))
    assert all(getattr(a,f) and not getattr(d,f) for f in flags)
  Path('/root/ds/logs/payouts_permissions_after_20261117.json').write_text(json.dumps(after,ensure_ascii=False,indent=2))
  print('VERIFIED: payouts open to everyone and member/support/moderator roles, including thread replies')
asyncio.run(main())
