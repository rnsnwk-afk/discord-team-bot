import asyncio,json
from pathlib import Path
from dotenv import dotenv_values
import aiohttp
async def main():
 c=dotenv_values('/root/ds/.env');g=c['GUILD_ID'];base='https://discord.com/api/v10'
 async with aiohttp.ClientSession(headers={'Authorization':'Bot '+c['DISCORD_TOKEN']}) as s:
  async def get(path):
   async with s.get(base+path) as r:
    if r.status!=200:raise RuntimeError(f'{r.status} {path}')
    return await r.json()
  roles=await get(f'/guilds/{g}/roles');channels=await get(f'/guilds/{g}/channels');members=await get(f'/guilds/{g}/members?limit=1000')
  snapshot={'roles':roles,'channels':channels,'members':members}
  Path('/root/ds/logs/permissions_before_fix_20261117.json').write_text(json.dumps(snapshot,ensure_ascii=False,indent=2))
  print('ROLES',[(r['id'],r['name'],r['permissions']) for r in roles])
  print('MEMBERS',len(members),'without roles',sum(not m['roles'] for m in members))
  for ch in channels:
   if ch['type'] in (0,4,15):print('CHANNEL',ch['id'],ch['name'],json.dumps(ch.get('permission_overwrites',[])))
asyncio.run(main())
