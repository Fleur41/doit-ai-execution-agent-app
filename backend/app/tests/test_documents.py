import io
import json
import uuid
import zipfile
from xml.sax.saxutils import escape

import pytest

from app.core.errors import AppError
from app.services.documents.reader import passages, read_document
from app.tests.fakes import text, tool
from app.tests.test_agent import send

D = "/api/v1/agent/document"
LEASE = "Rental contract\nThe rent is 900 euros a month.\n" \
    "Sign and return this contract by 5 January.\nPets are allowed."


def docx(*paragraphs: str, xml: str | None = None) -> bytes:
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    body = "".join(f"<w:p><w:r><w:t>{escape(p)}</w:t></w:r></w:p>" for p in paragraphs)
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w") as z:
        z.writestr("word/document.xml", xml or f'<w:document xmlns:w="{ns}"><w:body>{body}</w:body></w:document>')
    return file.getvalue()


def pdf(line: str) -> bytes:
    """The smallest PDF with one line of text."""
    stream = f"BT /F1 12 Tf 50 700 Td ({line}) Tj ET".encode()
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
        b"<</Length %d>>stream\n%s\nendstream" % (len(stream), stream),
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    out, places = b"%PDF-1.4\n", []
    for n, body in enumerate(objects, 1):
        places.append(len(out))
        out += b"%d 0 obj%s\nendobj\n" % (n, body)
    start = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % p for p in places)
    return out + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % start


def answer(**changes):
    task = {"title": "Sign the contract", "source": "Sign and return this contract by 5 January.", "minutes": 17,
            "priority": "high", "day": None, "time": None}
    read = {"title": "Rental contract", "summary": "A contract for a flat.", "points": ["Rent: 900 euros"],
            "tasks": [task]}
    return text(json.dumps(read | changes))


def add(client, data: bytes, name="lease.txt", client_id=None):
    return client.post(D, files={"document": (name, data)}, data={"client_id": client_id or str(uuid.uuid4())})


def test_reads_every_kind():
    assert read_document(pdf("Pay the invoice before Friday")) == "Pay the invoice before Friday"
    assert read_document(docx("Fish & chips", "Second line")) == "Fish & chips\nSecond line"
    assert read_document("Grüße an alle Leser".encode("cp1252")) == "Grüße an alle Leser"
    assert read_document("Grüße an alle Leser".encode("utf-16")) == "Grüße an alle Leser"


@pytest.mark.parametrize(("data", "code"), [
    (b"", "no_text"), (b"\x89PNG\0\0\0\0", "bad_document"), (b"%PDF-1.4 broken", "bad_document"),
    (pdf(""), "no_text"), (b"PK\x03\x04 nonsense", "bad_document"),
    (b"a" * (20 * 1024 * 1024 + 1), "document_too_large"),
    (docx(xml='<!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>'), "bad_document"),
    (docx(xml="<x>" + " " * (30 * 1024 * 1024) + "</x>"), "document_too_large"),
])
def test_refuses_what_it_cannot_read(data, code):
    with pytest.raises(AppError) as refused:
        read_document(data)
    assert refused.value.code == code


def test_passages_keep_their_order():
    long = "\n".join(f"Paragraph {n}. " + "Filler words here. " * 40 for n in range(30))
    found = passages(f"The deposit is 300.\n{long}\nThe deposit comes back in May.", "deposit")
    assert found.index("300") < found.index("May") and len(found) < 7000
    assert passages(long, "zebra") == ""


def test_summary_and_suggestions_wait_for_approval(client, sarvam):
    sarvam.replies = [answer()]
    message = add(client, LEASE.encode()).json()
    assert "A contract for a flat." in message["content"] and "- Rent: 900 euros" in message["content"]
    [card] = message["executions"]
    assert (card["tool"], card["status"]) == ("plan_goals", "proposed")
    [task] = card["preview"]["tasks"]
    assert task["estimated_minutes"] == 15 and "Sign and return" in task["description"]
    assert client.get("/api/v1/tasks").json()["total"] == 0
    [mine] = client.get("/api/v1/agent/conversations").json()["items"]
    assert mine["title"] == "Rental contract"


def test_a_made_up_quote_is_not_shown(client, sarvam):
    made_up = {"title": "Pay a fine", "source": "You owe 500.", "minutes": 10, "priority": "low"}
    sarvam.replies = [answer(tasks=[made_up])]
    [task] = add(client, LEASE.encode()).json()["executions"][0]["preview"]["tasks"]
    assert task["description"] == ""


def test_questions_are_answered_from_the_document(client, sarvam):
    sarvam.replies = [answer(tasks=[])]
    message = add(client, LEASE.encode()).json()
    assert message["executions"] == []
    sarvam.replies = [tool("read_document", {"words": "pets"}), text("Yes, pets are allowed.")]
    reply = send(client, "Can I have a cat?", conversation_id=message["conversation_id"])
    assert "Pets are allowed" in reply["executions"][0]["result"]["passages"]
    assert "lease.txt" in sarvam.requests[-2].content.decode()


def test_no_document_in_other_conversations(client, sarvam):
    sarvam.replies = [tool("read_document", {"words": "pets"}), text("Which document?")]
    assert send(client, "What does it say?")["executions"][0]["status"] == "failed"


def test_sent_twice_is_read_once(client, sarvam):
    sarvam.replies = [answer()]
    id_ = str(uuid.uuid4())
    first = add(client, LEASE.encode(), client_id=id_).json()
    assert add(client, LEASE.encode(), client_id=id_).json()["id"] == first["id"] and len(sarvam.requests) == 1


def test_errors_reach_the_user(client, sarvam):
    assert add(client, b"\0\0\0").json()["error"]["code"] == "bad_document"
    sarvam.replies = [text("no"), text("still no")]
    assert add(client, LEASE.encode()).status_code == 503
