import json
import threading
import urllib.request
import uuid

import pytest

from cra.cli import main
from cra.evaluate import load
from cra.pdfwrite import to_pdf
from cra.rules import RULES
from cra.web import make_server, parse_multipart


def test_cli_analyze_writes_reports_and_fail_on(contracts, tmp_path, capsys):
    out = tmp_path / "r"
    code = main(
        ["analyze", str(contracts / "residential-lease.txt"), "--party", "Tenant", "--out", str(out), "--lang", "ka"]
    )
    assert code == 0
    assert (out / "report.md").exists() and (out / "report.html").exists()
    assert json.loads((out / "report.json").read_text(encoding="utf-8"))["language"] == "ka"
    assert "Risk index" in capsys.readouterr().out
    assert main(["analyze", str(contracts / "residential-lease.txt"), "--party", "Tenant", "--fail-on", "high"]) == 2
    assert (
        main(
            ["analyze", str(contracts / "freelance-services-balanced.txt"), "--party", "Contractor", "--fail-on", "low"]
        )
        == 0
    )


def test_cli_eval_and_risks(root, tmp_path, capsys):
    report = tmp_path / "eval.json"
    assert main(["eval", str(root / "data/gold/dev.jsonl"), "--ablation", "--json", str(report)]) == 0
    data = json.loads(report.read_text())
    assert set(next(iter(data.values()))) == {"full", "no-direction", "no-excludes"}
    assert main(["eval", str(root / "data/gold/dev.jsonl"), "--min-f1", "1.01"]) == 1
    assert main(["risks"]) == 0
    assert "unilateral_change" in capsys.readouterr().out


def test_cli_reports_bad_input(tmp_path, capsys):
    assert main(["analyze", str(tmp_path / "missing.pdf")]) == 1
    assert "no such file" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["dev", "test", "stress"])
def test_gold_files_are_valid(root, name):
    items = load(root / f"data/gold/{name}.jsonl")
    ids = [i["id"] for i in items]
    assert len(ids) == len(set(ids))
    assert all(i["party"] in i["parties"] for i in items)


def test_gold_covers_every_risk(root):
    labels = set()
    for name in ("dev", "test"):
        for item in load(root / f"data/gold/{name}.jsonl"):
            labels |= set(item["labels"])
    assert labels == {r.key for r in RULES}


def _multipart(fields: dict, files: dict) -> tuple[str, bytes]:
    boundary = uuid.uuid4().hex
    body = b""
    for k, v in fields.items():
        body += f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    for k, (fname, data) in files.items():
        body += (
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{fname}"\r\n'
                "Content-Type: application/pdf\r\n\r\n"
            ).encode()
            + data
            + b"\r\n"
        )
    body += f"--{boundary}--\r\n".encode()
    return f"multipart/form-data; boundary={boundary}", body


def test_parse_multipart():
    ctype, body = _multipart({"party": "Tenant"}, {"file": ("a.pdf", b"%PDF-1.4 data")})
    fields = parse_multipart(ctype, body)
    assert fields["party"][1] == b"Tenant" and fields["file"] == ("a.pdf", b"%PDF-1.4 data")


@pytest.fixture
def server():
    srv = make_server("127.0.0.1", 0)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()
    srv.server_close()


def test_web_upload(server, contracts):
    assert b"Contract risk analyzer" in urllib.request.urlopen(server + "/").read()
    pdf = to_pdf((contracts / "saas-subscription.txt").read_text(encoding="utf-8"))
    ctype, body = _multipart({"party": "Customer", "lang": "en"}, {"file": ("saas.pdf", pdf)})
    req = urllib.request.Request(server + "/analyze", data=body, headers={"Content-Type": ctype})
    page = urllib.request.urlopen(req).read().decode()
    assert "The other side can change the deal on its own" in page and "not legal advice" in page


def test_web_rejects_empty_upload(server):
    ctype, body = _multipart({"party": "x"}, {})
    req = urllib.request.Request(server + "/analyze", data=body, headers={"Content-Type": ctype})
    with pytest.raises(urllib.error.HTTPError) as err:
        urllib.request.urlopen(req)
    assert err.value.code == 400
