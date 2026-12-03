import os
from dotenv import load_dotenv
load_dotenv()
from openai import OpenAI

c = OpenAI(base_url=os.environ["LEHMUS_URL"], api_key=os.environ["LEHMUS_KEY"])

for m in (os.environ["JUDGE_MODEL"], os.environ["FAST_MODEL"]):
    r = c.chat.completions.create(model=m, messages=[{"role": "user", "content": "Say OK"}])
    print(m, "->", r.choices[0].message.content)

e = c.embeddings.create(model=os.environ["EMBED_MODEL"], input="Bananas are yellow.")
print("embedding length:", len(e.data[0].embedding))