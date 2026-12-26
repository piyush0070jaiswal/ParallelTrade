"""Local dashboard HTTP adapter. The C++ executable owns validation, trading and comparison."""
import argparse
import csv
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
import threading
from urllib.parse import urlsplit, parse_qs
import zipfile
from market.collect import DATA
from market import sync
from market import contracts, service, storage
from market.service import dispatch
from market.research import snapshot, minute_csv

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
MODES = ("serial", "pool", "partition", "dag", "adaptive", "precompute")
HEADER = "start_ist,symbol,open_p,high_p,low_p,close_p,volume"
MAX_BYTES = 20 * 1024**2
MAX_ROWS = 200_000
TOKEN = secrets.token_hex(24)
SLOT = threading.BoundedSemaphore(1)


def executable():
    filename = "paralleltrade.exe" if os.name == "nt" else "paralleltrade"
    for path in (BUILD / "Release" / filename, BUILD / filename):
        if path.is_file():
            return path
    raise FileNotFoundError("Build paralleltrade first")


def normalize(content, dest):
    """Support engine paise and common rupee OHLCV columns without floating point."""
    try:
        source = io.StringIO(content.decode("utf-8-sig"), newline="")
    except UnicodeError:
        raise ValueError("Use UTF-8 text for the CSV.") from None
    rows = csv.reader(source, strict=True)
    header = [v.strip().lower() for v in next(rows, [])]
    native = HEADER.split(",")
    rupees = "timestamp,symbol,open,high,low,close,volume".split(",")
    if sorted(header) == sorted(native):
        keys = native
    elif sorted(header) == sorted(rupees):
        keys = rupees
    else:
        raise ValueError("Check the CSV header. Expected " + HEADER + " or " + ",".join(rupees))
    positions = [header.index(k) for k in keys]
    count = 0
    with dest.open("w", encoding="utf-8", newline="") as out:
        out.write(HEADER+"\n")
        for count, fields in enumerate(rows, 1):
            if count > MAX_ROWS:
                raise ValueError("Limit the session to 200,000 bars.")
            if len(fields) != 7 or any(re.search(r'[,\r\n\x00"]', x) for x in fields):
                raise ValueError(f"Line {count+1} needs seven single-line fields.")
            row = [fields[i].strip() for i in positions]
            if keys is rupees:
                stamp = row[0].replace(" ", "T")
                if len(stamp) == 16:
                    stamp += ":00"
                row[0] = stamp + ("+05:30" if len(stamp) == 19 else "")
                for i in range(2, 6):
                    if not re.fullmatch(r"[0-9]{1,17}(?:\.[0-9]{1,2})?", row[i]):
                        raise ValueError(f"Line {count+1} requires positive INR prices with at most two decimals.")
                    whole, _, fraction = row[i].partition(".")
                    row[i] = whole + fraction.ljust(2, "0")
            out.write(",".join(row)+"\n")
    return count


def options(query):
    params = parse_qs(query, keep_blank_values=True, max_num_fields=8)
    allowed = {"mode","cash","workers","capacity","trace","all","steal"}
    params.setdefault("strategy", ["breakout"])
    allowed.add("strategy")
    if set(params) != allowed or any(len(v)!=1 for v in params.values()):
        raise ValueError("Missing or repeated simulation settings.")
    p = {k:v[0] for k,v in params.items()}
    if p["strategy"] not in ("breakout", "robust31"):
        raise ValueError("Unknown strategy.")
    if p["mode"] not in (*MODES, "batch") or any(p[k] not in ("0","1") for k in ("trace","all","steal")):
        raise ValueError("Check execution mode and switches.")
    for key, lo, hi in [("workers",1,64), ("capacity",1,65536), ("cash",0,2**63-1)]:
        if not re.fullmatch("[0-9]{1,19}",p[key]) or not lo<=int(p[key])<=hi:
            raise ValueError(f"Check {key}. Expected an integer from {lo} to {hi}.")
    return p


def run_engine(*args):
    result = subprocess.run([executable(), *args], capture_output=True, timeout=60)
    if result.returncode:
        error = (result.stderr or result.stdout).decode("utf-8","replace").strip()
        raise ValueError(error[:750] or "Engine failed to finish the replay.")
    return result.stdout.decode("utf-8")


def compare_batch(source, params):
    unit = int(params["cash"])
    if not 0 < unit <= (2**63-1)//8:
        raise ValueError("Choose a positive starting amount that can be multiplied by eight.")
    balances = ",".join(str(unit*i) for i in range(1, 9))

    def compute(workers):
        raw = run_engine("batch", "--input", source, "--workers", workers,
                         "--strategy", params["strategy"], "--balances-paise", balances)
        rows = list(csv.DictReader(io.StringIO(raw)))
        if len(rows) != 8:
            raise ValueError("Incomplete batch.")
        return rows

    serial, parallel = compute("1"), compute(params["workers"])
    for a, b in zip(serial, parallel):
        if any(a[k] != b[k] for k in ("index","strategy","initial_p","final_p","pnl_p","trades")):
            raise ValueError("Batch summaries differ from serial.")
    return json.dumps(dict(serial_ns=serial[0]["batch_ns"], rows=parallel)).encode()



def simulate(content, params):
    work = Path(os.getenv("PT_WORK",ROOT / "work"))
    work.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="session-",dir=work) as temp:
        folder = Path(temp)
        source = folder / "market.csv"
        n = normalize(content, source)
        mode = params["mode"]
        if mode == "batch":
            return compare_batch(source, params)
        if n>50000 and mode=="dag" and params["trace"]=="1":
            raise ValueError("For a DAG trace, choose up to 50,000 bars or clear Capture task trace.")
        runs = [(m, False) for m in MODES if m in ("serial",mode) or params["all"]=="1"]
        if params["trace"]=="1":
            runs.append((mode,True))
        output = io.BytesIO()
        with zipfile.ZipFile(output,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
            archive.write(source,"market.csv")
            for variant,trace in runs:
                name = variant + ("-trace" if trace else "")
                dest = folder / name
                args = ["simulate","--input",source,"--mode",variant,"--cash-paise",params["cash"],
                        "--strategy",params["strategy"],"--output",dest]
                if variant!="serial":
                    args.extend(["--workers",params["workers"],"--queue-capacity",params["capacity"]])
                if variant=="adaptive":
                    args.extend(["--stealing","on" if params["steal"]=="1" else "off"])
                if trace:
                    args.append("--trace")
                run_engine(*args)
                run_engine("compare","--reference",folder/"serial","--candidate",dest,
                           "--output",dest/"comparison.txt")
                for path in sorted(dest.iterdir()):
                    archive.write(path,name+"/"+path.name)
        return output.getvalue()


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(60)

    def send(self, code, data, mime):
        self.send_response(code)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header('X-Frame-Options','DENY')
        if getattr(self,'market_cookie',None) and code==200:
            self.send_header('Set-Cookie',self.market_cookie)
        self.end_headers()
        self.wfile.write(data)

    def fail(self, code, reason):
        self.send(code, json.dumps({"error":reason}).encode(), "application/json")

    def parse_request(self):
        if not super().parse_request():
            return False
        # A local server must not answer a rebinding request from another hostname.
        if self.server.server_address[0] == "127.0.0.1":
            host = self.headers.get("Host","").partition(":")[0].lower()
            if host not in ("127.0.0.1","localhost"):
                self.fail(403,"Use the local dashboard URL.")
                return False
        return True

    def log_request(self, code="-", size="-"):
        # Do not log settings, uploaded prices or filenames.
        self.log_message("%s %s",self.command,code)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in ("/","/index.html") and (DATA/'snapshot.json').exists():
            data=(ROOT/'viewer/market.html').read_bytes()
            if self.server.transfer:
                data=data.replace(b'<head>',b'<head><meta name="project-download">',1)
            return self.send(200,data,"text/html; charset=utf-8")
        if path=='/market.csv' and (DATA/'snapshot.json').exists():
            return self.send(200,minute_csv(),"text/csv")
        if path=='/sources.json' and (DATA/'snapshot.json').exists():
            return self.send(200,json.dumps(snapshot()['sources'],indent=2).encode(),"application/json")
        if path in ("/","/lab","/viewer.html","/index.html"):

            data = (ROOT/"viewer/index.html").read_bytes()
            data = data.replace(b"<head>",f'<head><meta name="engine" content="{TOKEN}">'.encode(),1)
            if (DATA/'snapshot.json').exists() and path=='/lab':
                data=data.replace(b'<head>',b'<head><meta name="real-session">',1)
            if self.server.transfer:
                data=data.replace(b"<head>",b'<head><meta name="project-download">',1)
            return self.send(200,data,"text/html; charset=utf-8")
        assets = {"/template.csv": ROOT/"fixtures/two_symbols.csv",
                  "/breakout-day.csv": ROOT/"fixtures/breakout-day.csv"}
        if self.server.transfer:
            for file in ("trading.zip","files.json","index.html"):
                assets["/download" if file=="index.html" else "/"+file]=self.server.transfer/file
        if path not in assets or not assets[path].is_file():
            return self.fail(404,"Unknown resource.")
        resource=assets[path]
        self.send(200,resource.read_bytes(),mimetypes.guess_type(resource.name)[0] or "application/octet-stream")

    def do_POST(self):
        url = urlsplit(self.path)
        if not re.fullmatch("/api/(simulate|market/[a-z_]+)",url.path):
            return self.fail(404,"Unknown endpoint.")
        try:
            storage.throttle(service.connect,self.client_address[0],url.path.split("/")[-1])
        except storage.Limited as exc:
            return self.fail(429,str(exc))
        except Exception:
            return self.fail(503,"Store unavailable.")
        if url.path.startswith('/api/market/'):
            if (self.headers.get('X-PT')!='research' or self.headers.get_content_type()!='application/json'
                    or self.headers.get('Sec-Fetch-Site','same-origin')!='same-origin'):
                return self.fail(403,'Use this dashboard to submit a request.')
            size=self.headers.get('Content-Length','')
            if not re.fullmatch('[0-9]{1,5}',size) or not 0<int(size)<=8192:
                return self.fail(413,'Request too large.')
            try:
                body=contracts.parse(self.rfile.read(int(size)))
                if not isinstance(body,dict):
                    raise TypeError()
                value=dispatch(self,url.path.split('/')[-1],body)
                return self.send(200,json.dumps(value,allow_nan=False).encode(),'application/json')
            except (TypeError,KeyError,IndexError,AttributeError,RecursionError,OverflowError):
                return self.fail(422,'Check the request settings.')
            except storage.Limited as e:
                return self.fail(429,str(e))
            except PermissionError as e:
                return self.fail(403,str(e)[:200])
            except ValueError as e:
                return self.fail(422,str(e)[:200])
            except (OSError,subprocess.TimeoutExpired):
                return self.fail(503,'Market files or engine unavailable. Check your installation.')
            except Exception:
                return self.fail(500,'Request could not be completed.')
        if url.path != "/api/simulate":
            return self.fail(404,"Unknown simulation endpoint.")
        if (self.headers.get("X-ParallelTrade")!=TOKEN or
                self.headers.get("Sec-Fetch-Site","same-origin")!="same-origin"):
            return self.fail(403,"Reload the dashboard before running the simulation.")
        if self.headers.get_content_type()!="text/csv":
            return self.fail(415,"Select a CSV file.")
        length = self.headers.get("Content-Length","")
        if not re.fullmatch("[0-9]{1,10}",length) or not 0<int(length)<=MAX_BYTES:
            return self.fail(413,"Select a nonempty CSV up to 20 MiB.")
        if not SLOT.acquire(blocking=False):
            return self.fail(409,"A simulation is already running. Try again shortly.")
        try:
            params=options(url.query)
            body=self.rfile.read(int(length))
            if len(body)!=int(length):
                raise ValueError("Upload interrupted. Select the file again.")
            data=simulate(body,params)
        except (ValueError,csv.Error) as e:
            return self.fail(422,str(e))
        except subprocess.TimeoutExpired:
            return self.fail(504,"Replay timed out. Select fewer rows or reduce tracing.")
        except OSError:
            return self.fail(500,"The engine could not start or write its output. Check the build and disk space.")
        finally:
            SLOT.release()
        self.send(200,data,"application/json" if params["mode"]=="batch" else "application/zip")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host",default="127.0.0.1")
    parser.add_argument("--port",type=int,default=3000)
    parser.add_argument("--transfer",type=Path,help="Optional folder with the project download")
    parser.add_argument("--no-build",action="store_true",help="Use the existing release executable")
    args=parser.parse_args()
    if os.getenv("PT_ORIGIN") or storage.secret("PT_DATABASE_URL"):
        raise SystemExit("Use production:create_app() with Gunicorn for managed deployments.")
    if not args.no_build:
        try:
            subprocess.run(["cmake","-S",ROOT,"-B",BUILD,"-DCMAKE_BUILD_TYPE=Release"],check=True)
            subprocess.run(["cmake","--build",BUILD,"--config","Release","--target","paralleltrade","research",
                            "--parallel","4"],check=True)
        except (OSError,subprocess.CalledProcessError):
            raise SystemExit("Build failed. Check CMake and your C++20 compiler. See README.md.")
    executable()
    if not (DATA/'snapshot.json').exists():
        print('Downloading the NIFTY 50 snapshot. This can take several minutes.',flush=True)
        sync.bootstrap()
    with ThreadingHTTPServer((args.host,args.port),Handler) as server:
        server.transfer=args.transfer
        stop=sync.start()
        print(f"ParallelTrade is ready at http://{args.host}:{server.server_port}/",flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()


if __name__=="__main__":
    main()
