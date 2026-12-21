"""A tiny fake gvmd speaking enough GMP over a Unix socket for the OpenVAS plugin tests."""
import socketserver
import threading
import xml.etree.ElementTree as ET
from pathlib import Path

REPORT = (Path(__file__).parent / "openvas_report.xml").read_text()
TASK_ID = "11111111-2222-3333-4444-555555555555"
REPORT_ID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
CONFIG_ID = "daba56c8-73ec-11df-a475-002264764cea"
PORTS_ID = "33d0cd82-57c6-11e1-8ed1-406186ea4fc5"
SCANNER_ID = "08b69003-5fc2-4037-a479-93b440211c73"


class State:
    def __init__(self, password: str):
        self.password = password
        self.commands: list[ET.Element] = []
        self.polls = 0
        self.done_after = 2          # get_tasks calls before the task reports Done
        self.stopped = False


def _answer(cmd: ET.Element, st: State, authed: bool) -> tuple[str, bool]:
    tag = cmd.tag
    if tag == "authenticate":
        ok = cmd.findtext("credentials/password") == st.password and cmd.findtext("credentials/username") == "admin"
        return (f'<authenticate_response status="{200 if ok else 400}" status_text="{"OK" if ok else "Authentication failed"}"/>', ok)
    if tag == "get_version":
        return '<get_version_response status="200"><version>22.4</version></get_version_response>', authed
    if not authed:
        return f'<{tag}_response status="401" status_text="Authenticate first"/>', authed
    if tag == "get_configs":      # real GMP name (python-gvm calls it get_scan_configs, but sends <get_configs>)
        return (f'<get_configs_response status="200"><config id="{CONFIG_ID}"><name>Full and fast</name></config>'
                '<config id="d21f6c81-2b88-4ac1-b7b4-a2a9f2ad4663"><name>Base</name></config></get_configs_response>'), authed
    if tag == "get_port_lists":
        return f'<get_port_lists_response status="200"><port_list id="{PORTS_ID}"><name>All IANA assigned TCP</name></port_list></get_port_lists_response>', authed
    if tag == "get_scanners":
        return f'<get_scanners_response status="200"><scanner id="{SCANNER_ID}"><name>OpenVAS Default</name></scanner></get_scanners_response>', authed
    if tag == "create_target":
        return '<create_target_response status="201" id="99999999-0000-0000-0000-000000000001"/>', authed
    if tag == "create_task":
        return f'<create_task_response status="201" id="{TASK_ID}"/>', authed
    if tag == "start_task":
        return f'<start_task_response status="202"><report_id>{REPORT_ID}</report_id></start_task_response>', authed
    if tag == "stop_task":
        st.stopped = True
        return '<stop_task_response status="202"/>', authed
    if tag == "get_tasks":
        if cmd.get("task_id"):
            st.polls += 1
        done = st.polls >= st.done_after
        status, progress = ("Done", "-1") if done else ("Running", "42")
        return (f'<get_tasks_response status="200"><task id="{TASK_ID}"><name>osint case</name><status>{status}</status>'
                f'<progress>{progress}</progress><report_count>1<finished>1</finished></report_count>'
                f'<last_report><report id="{REPORT_ID}"><severity>9.8</severity></report></last_report></task></get_tasks_response>'), authed
    if tag == "get_reports":
        if cmd.get("report_id") != REPORT_ID:
            return '<get_reports_response status="404" status_text="Failed to find report"/>', authed
        return f'<get_reports_response status="200">{REPORT}</get_reports_response>', authed
    return BOGUS, authed


BOGUS = '<gmp_response status="400" status_text="Bogus command name"/>'


def serve(path: str, st: State) -> socketserver.UnixStreamServer:
    class Handler(socketserver.BaseRequestHandler):
        def handle(self):
            parser, depth, authed = ET.XMLPullParser(events=("start", "end")), 0, False
            while chunk := self.request.recv(65536):
                parser.feed(chunk)
                for ev, elem in parser.read_events():
                    depth += 1 if ev == "start" else -1
                    if depth == 0:
                        st.commands.append(elem)
                        reply, authed = _answer(elem, st, authed)
                        self.request.sendall(reply.encode())
                        if reply == BOGUS:   # like real gvmd: an unknown command ends the session
                            return
                        parser = ET.XMLPullParser(events=("start", "end"))

    srv = socketserver.ThreadingUnixStreamServer(path, Handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
