import asyncio,json,sys
from pathlib import Path
sys.path.insert(0,'/root/ds')
import aiohttp,discord
from dotenv import dotenv_values
from config import SERVER_STRUCTURE
async def main():
 cfg=dotenv_values('/root/ds/.env');gid=cfg['GUILD_ID'];base='https://discord.com/api/v10'
 snapshot=json.loads(Path('/root/ds/logs/permissions_before_fix_20261117.json').read_text())
 specs={ch.name:ch for cat in SERVER_STRUCTURE for ch in cat.channels if ch.access_mode in ('member_chat','service_chat','profits_chat')}
 changes=[]
 async with aiohttp.ClientSession(headers={'Authorization':'Bot '+cfg['DISCORD_TOKEN'],'X-Audit-Log-Reason':'Fix member chat access and thread replies'}) as session:
  for channel in snapshot['channels']:
   if channel['name'] not in specs:continue
   spec=specs[channel['name']]
   old=next((o for o in channel['permission_overwrites'] if o['id']==gid),{'allow':'0','deny':'0'})
   allow=discord.Permissions(int(old['allow']));deny=discord.Permissions(int(old['deny']))
   flags={'view_channel':True,'send_messages':True,'send_messages_in_threads':True,'read_message_history':True,'add_reactions':True,'use_application_commands':True}
   if spec.access_mode in ('service_chat','profits_chat'):flags.update(attach_files=True,embed_links=True)
   for flag in flags:setattr(allow,flag,True);setattr(deny,flag,False)
   url=f'{base}/channels/{channel["id"]}/permissions/{gid}'
   async with session.put(url,json={'type':0,'allow':str(allow.value),'deny':str(deny.value)}) as r:
    if r.status!=204:raise RuntimeError(f'Permission update failed: {r.status} {channel["name"]}')
   async with session.get(f'{base}/channels/{channel["id"]}') as r:
    r.raise_for_status();updated=await r.json()
   actual=next(o for o in updated['permission_overwrites'] if o['id']==gid)
   assert int(actual['allow'])==allow.value and int(actual['deny'])==deny.value
   changes.append({'channel':channel['name'],'id':channel['id'],'before':old,'after':actual})
   print('VERIFIED',channel['name'],flush=True)
 Path('/root/ds/logs/chat_permissions_fix_20261117.json').write_text(json.dumps(changes,ensure_ascii=False,indent=2))
asyncio.run(main())
