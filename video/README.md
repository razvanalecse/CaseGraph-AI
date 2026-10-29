# Demo video

`CaseGraph_AI_demo_3min.mp4`: the jury demo, exactly 3:00, 1440×900, English captions.

It opens with the title slide and a page of each role (client, operator, supervisor, admin), all within the first 12 seconds. It then shows the coordinator agent on a free local model and the recorded Claude run, the agents at work in the Arena,
PDF forensics, refinancing, mortgage and co-borrower cases, the client portal round trip, manual vs. agents,
savings, unexpected situations, the AI Act pack and bank adoption. All data is synthetic and fictitious.

Regenerate it against a server running on a copy of the database (the script resets the demo and the Live Room;
it does not call the paid AI):

    PYTHONPATH=src .venv/bin/python scripts/record_jury_demo.py --base http://127.0.0.1:8002
