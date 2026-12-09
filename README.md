# Zad Music API

| Endpoint | Kaam |
|---|---|
| `/play?song=Lofar&key=KEY` | gaana chalata hai |
| `/download?song=Lofar&key=KEY` | file download |
| `/info?song=Lofar&key=KEY` | JSON info + links |
| `/search?q=Lofar&key=KEY` | kai results (id ke saath), phir `/play?id=ID&key=KEY` |
| `POST /admin/keys?name=Rahul` | nayi key (header `X-Admin-Key`) |
| `GET /admin/keys` | saari keys + kitni requests |
| `DELETE /admin/keys/KEY` | key hatao |

Docs: `/docs`

## Local chalao
    pip install -r requirements.txt
    uvicorn src.main:app --reload

## Render pe deploy
GitHub repo -> Render -> New -> Web Service -> repo chuno (Docker) -> Deploy.
Environment: `API_KEYS`, `ADMIN_KEY`.

Note: Render free par keys.db redeploy/sleep ke baad reset ho sakti hai; `API_KEYS` env wali keys hamesha rehti hain.

## Kisi bhi website par use karo
CORS on hai, to kisi bhi site ka JavaScript API call kar sakta hai.

```html
<audio controls src="https://TUMHARA-APP.onrender.com/play?song=Lofar&key=KEY"></audio>
<a href="https://TUMHARA-APP.onrender.com/download?song=Lofar&key=KEY">Download</a>
```
Pura demo player: `examples/player.html` (API link aur key badlo, bas).

Sirf apni site allow karni ho: env `CORS_ORIGINS=https://meri-site.com`.
Website ke liye alag key banao (`POST /admin/keys?name=meri-site`), kyunki key page ke source mein dikhti hai.
