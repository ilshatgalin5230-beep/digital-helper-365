import hashlib, hmac, os, secrets, sqlite3, time, uuid
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

BASE=Path(__file__).resolve().parent
DB_PATH=Path(os.getenv("DATABASE_PATH", str(BASE/"digital_helper.sqlite3")))
COOKIE_SECURE=os.getenv("COOKIE_SECURE","false").lower()=="true"
SESSION_SECONDS=7*24*60*60
ROUNDS=310_000
STATUSES={"Новая","В работе","Завершена"}
app=FastAPI(title="Цифровой помощник 365 API",version="0.2.0")

def db():
    DB_PATH.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(DB_PATH); c.row_factory=sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS organizations(id TEXT PRIMARY KEY,name TEXT NOT NULL,created_at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,organization_id TEXT NOT NULL REFERENCES organizations(id),email TEXT NOT NULL UNIQUE COLLATE NOCASE,password_hash TEXT NOT NULL,created_at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,expires_at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS leads(id TEXT PRIMARY KEY,organization_id TEXT NOT NULL REFERENCES organizations(id),name TEXT NOT NULL,contact TEXT NOT NULL DEFAULT '',topic TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'Новая',created_at INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_leads_org ON leads(organization_id);
        """)
@app.on_event("startup")
def startup(): init_db()

def hash_password(p):
    salt=secrets.token_bytes(16)
    d=hashlib.pbkdf2_hmac("sha256",p.encode(),salt,ROUNDS)
    return "pbkdf2_sha256$"+str(ROUNDS)+"$"+salt.hex()+"$"+d.hex()
def verify_password(p,stored):
    try:
        alg,n,salt,digest=stored.split("$",3)
        if alg!="pbkdf2_sha256": return False
        actual=hashlib.pbkdf2_hmac("sha256",p.encode(),bytes.fromhex(salt),int(n)).hex()
        return hmac.compare_digest(actual,digest)
    except (ValueError,TypeError): return False
def token_hash(t): return hashlib.sha256(t.encode()).hexdigest()

class Register(BaseModel):
    organization:str=Field(min_length=2,max_length=100)
    email:str=Field(min_length=5,max_length=254)
    password:str=Field(min_length=10,max_length=128)
class Login(BaseModel):
    email:str=Field(min_length=5,max_length=254)
    password:str=Field(min_length=1,max_length=128)
class Lead(BaseModel):
    name:str=Field(min_length=1,max_length=120)
    contact:str=Field(default="",max_length=160)
    topic:str=Field(min_length=1,max_length=1000)
    status:str=Field(default="Новая",max_length=20)
class Status(BaseModel):
    status:str=Field(min_length=1,max_length=20)

def new_session(response,user_id):
    token=secrets.token_urlsafe(32); expiry=int(time.time())+SESSION_SECONDS
    with db() as c:
        c.execute("DELETE FROM sessions WHERE expires_at < ?",(int(time.time()),))
        c.execute("INSERT INTO sessions VALUES(?,?,?)",(token_hash(token),user_id,expiry))
    response.set_cookie("dh365_session",token,max_age=SESSION_SECONDS,httponly=True,secure=COOKIE_SECURE,samesite="strict",path="/")

def require_user(request:Request):
    token=request.cookies.get("dh365_session")
    if not token: raise HTTPException(401,"Сначала войдите в систему")
    with db() as c:
        row=c.execute("""SELECT u.id,u.email,u.organization_id,o.name AS organization
        FROM sessions s JOIN users u ON u.id=s.user_id JOIN organizations o ON o.id=u.organization_id
        WHERE s.token_hash=? AND s.expires_at>?""",(token_hash(token),int(time.time()))).fetchone()
    if not row: raise HTTPException(401,"Сессия истекла. Войдите снова.")
    return dict(row)

@app.get("/",include_in_schema=False)
def home(): return FileResponse(BASE/"static"/"index.html")
@app.get("/health")
def health(): return {"status":"ok","version":"0.2.0"}
@app.post("/api/register",status_code=201)
def register(data:Register,response:Response):
    email=data.email.strip().lower()
    if "@" not in email or email.startswith("@") or email.endswith("@"): raise HTTPException(400,"Укажите корректный email")
    org_id,user_id=str(uuid.uuid4()),str(uuid.uuid4()); now=int(time.time())
    try:
        with db() as c:
            c.execute("INSERT INTO organizations VALUES(?,?,?)",(org_id,data.organization.strip(),now))
            c.execute("INSERT INTO users VALUES(?,?,?,?,?)",(user_id,org_id,email,hash_password(data.password),now))
    except sqlite3.IntegrityError: raise HTTPException(409,"Этот email уже зарегистрирован")
    new_session(response,user_id)
    return {"ok":True,"email":email,"organization":data.organization.strip()}
@app.post("/api/login")
def login(data:Login,response:Response):
    with db() as c: u=c.execute("SELECT id,password_hash FROM users WHERE email=?",(data.email.strip().lower(),)).fetchone()
    if not u or not verify_password(data.password,u["password_hash"]): raise HTTPException(401,"Неверный email или пароль")
    new_session(response,u["id"]); return {"ok":True}
@app.post("/api/logout")
def logout(request:Request,response:Response):
    t=request.cookies.get("dh365_session")
    if t:
        with db() as c: c.execute("DELETE FROM sessions WHERE token_hash=?",(token_hash(t),))
    response.delete_cookie("dh365_session",path="/",httponly=True,secure=COOKIE_SECURE,samesite="strict")
    return {"ok":True}
@app.get("/api/me")
def me(u=Depends(require_user)): return {"email":u["email"],"organization":u["organization"]}
@app.get("/api/leads")
def list_leads(u=Depends(require_user)):
    with db() as c: rows=c.execute("SELECT id,name,contact,topic,status,created_at FROM leads WHERE organization_id=? ORDER BY created_at DESC",(u["organization_id"],)).fetchall()
    return [dict(r) for r in rows]
@app.post("/api/leads",status_code=201)
def add_lead(data:Lead,u=Depends(require_user)):
    if data.status not in STATUSES: raise HTTPException(400,"Недопустимый статус")
    lid=str(uuid.uuid4())
    with db() as c: c.execute("INSERT INTO leads VALUES(?,?,?,?,?,?,?)",(lid,u["organization_id"],data.name.strip(),data.contact.strip(),data.topic.strip(),data.status,int(time.time())))
    return {"id":lid,"ok":True}
@app.patch("/api/leads/{lid}")
def update_lead(lid:str,data:Status,u=Depends(require_user)):
    if data.status not in STATUSES: raise HTTPException(400,"Недопустимый статус")
    with db() as c: cur=c.execute("UPDATE leads SET status=? WHERE id=? AND organization_id=?",(data.status,lid,u["organization_id"]))
    if not cur.rowcount: raise HTTPException(404,"Заявка не найдена")
    return {"ok":True}
@app.delete("/api/leads/{lid}")
def delete_lead(lid:str,u=Depends(require_user)):
    with db() as c: cur=c.execute("DELETE FROM leads WHERE id=? AND organization_id=?",(lid,u["organization_id"]))
    if not cur.rowcount: raise HTTPException(404,"Заявка не найдена")
    return {"ok":True}
