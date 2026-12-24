from orbitlab_core.mission_v3 import parse,interpret,Clarify,Flyby,ROOT,DATES
import asyncio,subprocess,json,os,sys
def request(text):
    row=parse(text)
    if row is None:return
    return interpret(row.model_dump_json(),text)

def explain(q):
    why={'destination':'Choose one supported destination.', 'choose_encounter':'Do you want a flyby? No capture or landing is available.',
         'departure':'Choose the reviewed date or explicitly select preset.',
         'constraints':'I cannot preserve all the supplied settings. Only the reviewed 400 km parking orbit, listed date, and finite dry mass of at least 1 kg are supported.'}
    msg=why.get(q.reason,'The requested '+q.reason+' is unsupported. No substitute flight was run.')
    if q.destination:msg+=f" Available example: Earth to {q.destination} flyby, depart {DATES[q.destination]}, mass 500 kg."
    return msg

async def execute(q):
    def run():
        result=subprocess.run([sys.executable,'replay_v3.py',q.destination,str(q.kg())],cwd=ROOT,
            capture_output=True,timeout=90,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
        response=json.loads(result.stdout)
        response['transfer']['request']=q.model_dump()
        return response
    return await asyncio.to_thread(run)

