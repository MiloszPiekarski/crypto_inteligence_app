"""`infra/compose/staging/brain-up.sh` z atrapą `docker` (ADR-0014 BA-17): start mózgu, zmiana reguł
silnika i awarie. Skrypt jest prawdziwy, uruchamiany w katalogu jak na serwerze."""

from __future__ import annotations

import fcntl
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
STAGING = ROOT / "infra/compose/staging"
BASH = shutil.which("bash") or "/bin/bash"
OLD, NEW = "sha-stary", "sha-nowy"
SUM, SUM2 = "a" * 64, "b" * 64
RULES, RULES2 = "be-2-0123456789ab\n", "be-3-ba9876543210\n"
OFF = "analiza newsów wyłączona: budżet roli to 0 USD\n"
EMPTY = "dziennik pusty: nie ma czego sprawdzić\n"

# Odpowiedzi atrapy: plik `<obraz>.<polecenie>` (treść) i `<obraz>.<polecenie>.kod` (kod wyjścia).
FAKE_DOCKER = """#!/bin/bash
echo "$GOATCASH_IMAGE_TAG $*" >> "$FAKE/log"
name=""
case "$*" in
  *"goatcash.brain engine"*) name=engine ;;
  *"goatcash.brain replay"*) name=replay ;;
  *"goatcash.brain detector"*) name=detector ;;
  *"goatcash.brain news --check"*) name=news ;;
  *" up "*" brain-news"*) name=newsup ;;
  *" up "*) name=up ;;
  *" stop "*) name=stop ;;
esac
f="$FAKE/$GOATCASH_IMAGE_TAG.$name"
[ ! -f "$f" ] || cat "$f"
[ ! -f "$f.wylacz" ] || : > .brain-off
[ ! -f "$f.kod" ] || exit "$(cat "$f.kod")"
"""


@dataclass
class Server:
    dir: Path
    fake: Path
    log: list[str] = field(default_factory=list[str])

    def says(self, tag: str, what: str, text: str = "", code: int = 0) -> None:
        (self.fake / f"{tag}.{what}").write_text(text, encoding="utf-8")
        (self.fake / f"{tag}.{what}.kod").write_text(str(code), encoding="utf-8")

    def state(self, name: str) -> str | None:
        path = self.dir / name
        return path.read_text(encoding="utf-8").strip() if path.exists() else None

    def up(self, tag: str = NEW) -> subprocess.CompletedProcess[str]:
        (self.fake / "log").write_text("", encoding="utf-8")
        path = f"{self.dir}/bin:{os.environ['PATH']}"
        done = subprocess.run(  # noqa: S603 - stała ścieżka skryptu z repo
            [BASH, str(self.dir / "brain-up.sh"), tag],
            env={
                **os.environ,
                "PATH": path,
                "FAKE": str(self.fake),
            },
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        self.log = (self.fake / "log").read_text(encoding="utf-8").splitlines()
        return done

    def did(self, what: str) -> list[str]:
        return [line for line in self.log if what in line]


@pytest.fixture
def server(tmp_path: Path) -> Server:
    work, fake = tmp_path / "compose", tmp_path / "fake"
    (work / "bin").mkdir(parents=True)
    fake.mkdir()
    shutil.copy2(STAGING / "brain-up.sh", work)
    for name, text in {
        "bin/docker": FAKE_DOCKER,
        "ensure-writer-role.sh": '#!/bin/bash\necho "konto $*" >> "$FAKE/log"\n'
        '[ ! -f "$FAKE/konto.$1.kod" ] || exit "$(cat "$FAKE/konto.$1.kod")"\n',
    }.items():
        (work / name).write_text(text, encoding="utf-8")
        (work / name).chmod(0o755)
    s = Server(work, fake)
    s.says(OLD, "engine", RULES)
    s.says(NEW, "engine", RULES)
    for tag in (OLD, NEW):
        s.says(tag, "replay", EMPTY, 4)
        s.says(tag, "news", OFF, 5)
    return s


def test_first_start(server: Server) -> None:
    done = server.up()
    assert done.returncode == 0, done.stdout + done.stderr
    assert server.log == [
        f"{NEW} compose --profile brain rm -sf brain-news",
        f"konto brain {NEW}",
        f"{NEW} compose --profile brain stop brain",
        f"{NEW} compose --profile brain run --rm --no-deps -T brain timeout 840 "
        "python -m goatcash.brain replay --seconds 480",
        f"{NEW} compose --profile brain run --rm --no-deps -T brain timeout 60 "
        "python -m goatcash.brain detector",
        f"{NEW} compose --profile brain up -d --no-deps --wait --wait-timeout 300 brain",
        f"{NEW} compose --profile brain run --rm --no-deps -T brain-news timeout 120 "
        "python -m goatcash.brain news --check",
    ]
    assert server.state(".brain-tag") == NEW


def test_brain_waits_for_the_measured_detector(server: Server) -> None:
    """ADR-0014 BA-17: wdrożenie kodu nie zaczyna dziennika przed zaliczonym pomiarem."""
    server.says(NEW, "detector", "bez zaliczonego pomiaru rg-3-x\n", 5)
    for _ in range(2):  # drugie wdrożenie tego samego obrazu też czeka
        done = server.up()
        assert done.returncode == 0, done.stdout + done.stderr
        assert "::notice title=Mózg AI czeka::" in done.stdout
        assert not server.did(" up ")
        assert server.state(".brain-tag") is None
    server.says(NEW, "detector", "zmierzony rg-3-x\n")
    assert server.up().returncode == 0
    assert server.did(" up ")


def test_the_new_image_is_asked_about_the_detector(server: Server) -> None:
    """Pierwszy start starego obrazu nie zapisał cyklu, a nowy obraz nie ma już pomiaru."""
    server.says(OLD, "up", "", 1)
    assert server.up(OLD).returncode == 1
    server.says(NEW, "detector", "bez zaliczonego pomiaru rg-3-x\n", 5)
    done = server.up()
    assert done.returncode == 0
    assert f"start obrazu {NEW} wstrzymany" in done.stdout
    assert server.did("detector")[0].startswith(NEW)
    assert not server.did(" up ")
    assert server.state(".brain-tag") == OLD


@pytest.mark.parametrize("code", [1, 2, 124, 125])
def test_no_answer_about_the_detector_is_an_error(server: Server, code: int) -> None:
    server.says(NEW, "detector", "", code)
    assert server.up().returncode == 1
    assert not server.did(" up ")
    assert server.state(".brain-tag") is None


def test_working_brain_does_not_depend_on_the_measurement(server: Server) -> None:
    """Zmiana progów detektora nie zatrzymuje biurka z otwartymi pozycjami: odmawia tylko kart."""
    server.up(OLD)
    server.says(OLD, "replay", f"ZGODNY\nostatnia suma {SUM}\n")
    server.says(NEW, "detector", "bez zaliczonego pomiaru rg-3-x\n", 5)
    assert server.up().returncode == 0
    assert server.did(" up ")
    assert not server.did("detector")


@pytest.mark.parametrize("code", [0, 3])
def test_same_rules_check_new_entries_without_a_stop(server: Server, code: int) -> None:
    """Sprawdzanie przy każdym wdrożeniu: przy zmianie reguł zostaje mało do policzenia."""
    server.up(OLD)
    server.says(OLD, "replay", f"ZGODNY\nostatnia suma {SUM}\n", code)
    assert server.up().returncode == 0
    assert server.did("replay")[0].endswith("replay --seconds 480")
    assert not server.did("stop")
    assert server.state(".brain-tag") == NEW
    assert server.state(".brain-checked") == SUM


def test_same_rules_forged_ledger_stops_the_brain(server: Server) -> None:
    server.up(OLD)
    server.says(OLD, "replay", "NIEZGODNY: wpis 3\n", 1)
    assert server.up().returncode == 1
    assert server.did("stop brain")
    assert not server.did(" up ")
    assert server.state(".brain-tag") == OLD


@pytest.mark.parametrize("code", [1, 2, 124, 125])
def test_same_rules_and_no_answer_do_not_stop_the_brain(server: Server, code: int) -> None:
    server.up(OLD)
    server.says(OLD, "replay", "", code)
    assert server.up().returncode == 0
    assert not server.did("stop")
    assert server.state(".brain-checked") is None


def test_same_image_only_restart(server: Server) -> None:
    server.up()
    assert server.up().returncode == 0
    assert not server.did("replay")


def test_new_rules_wait_until_everything_is_checked(server: Server) -> None:
    server.up(OLD)
    server.says(NEW, "engine", RULES2)
    server.says(OLD, "replay", f"CZĘŚĆ ZGODNA\nostatnia suma {SUM}\n", 3)
    assert server.up().returncode == 1
    assert server.did("stop brain")
    assert not server.did(" up ")
    assert server.state(".brain-tag") == OLD
    server.says(OLD, "replay", f"ZGODNY\nostatnia suma {SUM2}\n")
    assert server.up().returncode == 0  # powtórzenie zaczyna od sprawdzonej sumy
    assert server.did("replay")[0].endswith(f"--checked-to {SUM}")
    assert server.state(".brain-checked") == SUM2


def test_new_rules_old_image_checks_the_stopped_ledger(server: Server) -> None:
    server.up(OLD)
    server.says(NEW, "engine", RULES2)
    server.says(OLD, "replay", f"ZGODNY: 5 wpisów\nostatnia suma {SUM}\n")
    done = server.up()
    assert done.returncode == 0, done.stdout + done.stderr
    order = [w for line in server.log for w in ("stop brain", "replay", " up ") if w in line]
    assert order == ["stop brain", "replay", " up "]
    assert server.did("replay")[0].startswith(OLD)
    assert "--checked-to" not in server.did("replay")[0]
    assert server.state(".brain-checked") == SUM
    # następna zmiana reguł: poprzednia suma idzie do `--checked-to`
    third = "sha-trzeci"
    server.says(third, "engine", "be-4-aaaaaaaaaaaa\n")
    server.says(NEW, "replay", f"ZGODNY\nostatnia suma {SUM2}\n")
    assert server.up(third).returncode == 0
    assert server.did("replay")[0].endswith(f"replay --seconds 480 --checked-to {SUM}")
    assert server.state(".brain-checked") == SUM2


@pytest.mark.parametrize(
    ("text", "code"),
    [("NIEZGODNY: wpis 3\n", 1), ("", 124), ("ZGODNY, ale bez sumy\n", 0), ("baza\n", 2)],
)
def test_unchecked_ledger_keeps_the_brain_stopped(server: Server, text: str, code: int) -> None:
    server.up(OLD)
    server.says(NEW, "engine", RULES2)
    server.says(OLD, "replay", text, code)
    for _ in range(2):  # ponowienie wdrożenia niczego nie omija
        assert server.up().returncode == 1
        assert server.did("stop brain")
        assert not server.did(" up ")
        assert server.state(".brain-tag") == OLD
        assert server.state(".brain-checked") is None


def test_empty_ledger_has_nothing_to_check(server: Server) -> None:
    server.up(OLD)
    server.says(NEW, "engine", RULES2)
    server.says(OLD, "replay", EMPTY, 4)
    assert server.up().returncode == 0
    assert server.did(" up ")
    assert server.state(".brain-checked") is None


def test_unknown_version_does_not_start(server: Server) -> None:
    server.up(OLD)
    server.says(NEW, "engine", "", 1)
    assert server.up().returncode != 0
    assert not server.did(" up ")


def test_failed_start_is_reported_and_repeated(server: Server) -> None:
    """Nowa wersja mogła już coś zapisać, więc jej tag zostaje także po nieudanym starcie."""
    server.says(NEW, "up", "", 1)
    assert server.up().returncode == 1
    assert server.state(".brain-tag") == NEW


def test_forged_text_cannot_pass_as_an_empty_ledger(server: Server) -> None:
    """Recenzja wdrożenia BA2, U1: komunikat zawiera tekst z podrobionego wpisu."""
    server.up(OLD)
    server.says(NEW, "engine", RULES2)
    for text in (
        f"NIEZGODNY: wpis 12 z innej wersji silnika {EMPTY}",
        f"NIEZGODNY: wpis 12 z innej wersji silnika\nostatnia suma {SUM}\n",
    ):
        server.says(OLD, "replay", text, 1)
        assert server.up().returncode == 1
        assert not server.did(" up ")
        assert server.state(".brain-checked") is None


def test_forged_ledger_blocks_every_image_until_checked(server: Server) -> None:
    """U2: ponowne wdrożenie obrazu, który już pracował, nie omija blokady."""
    server.up(OLD)
    server.says(OLD, "replay", "NIEZGODNY: wpis 3\n", 1)
    assert server.up().returncode == 1
    for tag in (OLD, NEW):
        assert server.up(tag).returncode == 1
        assert not server.did(" up ")
    server.says(OLD, "replay", "", 2)
    assert server.up(OLD).returncode == 1
    server.says(OLD, "replay", f"ZGODNY\nostatnia suma {SUM}\n")
    assert server.up(OLD).returncode == 0
    assert server.state(".brain-blocked") is None


@pytest.mark.parametrize("code", [1, 2, 3, 124])
def test_unknown_previous_image_needs_a_checked_ledger(server: Server, code: int) -> None:
    text = f"CZĘŚĆ ZGODNA\nostatnia suma {SUM}\n" if code == 3 else ""
    server.says(NEW, "replay", text, code)
    assert server.up().returncode == 1
    assert server.did("stop brain")
    assert not server.did(" up ")


@pytest.mark.parametrize("tag", [OLD, NEW])
@pytest.mark.parametrize("text", ["", "be-2\n", "dowolny tekst\n"])
def test_unknown_rules_do_not_count_as_the_same(server: Server, tag: str, text: str) -> None:
    server.up(OLD)
    server.says(tag, "engine", text)
    assert server.up().returncode == 1
    assert not server.did(" up ")
    assert server.state(".brain-tag") == OLD


def test_sums_say_which_image_checks_the_rest(server: Server) -> None:
    server.up(OLD)
    server.says(NEW, "engine", RULES2)
    server.says(OLD, "replay", f"CZĘŚĆ ZGODNA\nostatnia suma {SUM}\n", 3)
    server.up()
    server.says(OLD, "replay", f"ZGODNY\nostatnia suma {SUM2}\n")
    done = server.up()
    lines = [x for x in (server.state(".brain-sums") or "").splitlines() if "suma" in x]
    assert [line.split(" ", 1)[1] for line in lines] == [
        f"suma {SUM} dalej {OLD}",
        f"suma {SUM2} dalej {NEW}",
    ]
    assert lines[1] in done.stdout  # historia zostaje też w logu wdrożenia


def test_every_call_has_a_time_limit(server: Server) -> None:
    """Suma limitów mieści się w limicie kroku deploy-staging.yml (test_workflows.py)."""
    server.up(OLD)
    server.up()
    limits = [line.split(" timeout ")[1].split()[0] for line in server.did(" run ")]
    assert limits == ["60", "60", "840", "60", "120"]


@pytest.mark.parametrize(
    ("text", "code", "state", "want"),
    [
        ("NIEZGODNY: wpis 3\n", 1, ".brain-blocked", ""),
        (f"ZGODNY\nostatnia suma {SUM}\n", 0, ".brain-checked", SUM),
    ],
)
def test_result_survives_a_broken_connection(
    server: Server, text: str, code: int, state: str, want: str
) -> None:
    """N1: zerwane ssh zamyka wyjście skryptu w trakcie sprawdzania."""
    server.up(OLD)
    server.says(OLD, "replay", text, code)
    read, write = os.pipe()
    os.close(read)
    done = subprocess.run(  # noqa: S603 - stała ścieżka skryptu z repo
        [BASH, str(server.dir / "brain-up.sh"), NEW],
        env={
            **os.environ,
            "PATH": f"{server.dir}/bin:{os.environ['PATH']}",
            "FAKE": str(server.fake),
        },
        stdout=write,
        stderr=write,
        check=False,
        timeout=30,
        restore_signals=True,
    )
    os.close(write)
    assert done.returncode != 0
    assert server.state(state) == want
    if code == 1:
        assert "stop brain" in (server.fake / "log").read_text(encoding="utf-8")
        assert server.up(OLD).returncode == 1  # blokada działa mimo zerwania


def test_unchecked_ledger_is_a_visible_warning(server: Server) -> None:
    server.up(OLD)
    server.says(OLD, "replay", "", 124)
    assert "::warning title=Dziennik mózgu niesprawdzony" in server.up().stdout


def test_first_image_is_on_record(server: Server) -> None:
    server.up()
    assert (server.state(".brain-sums") or "").endswith(f" pusty dalej {NEW}")


def test_restore_blocks_the_brain_first() -> None:
    """N2: cofnięty dziennik trzeba sprawdzić, zanim mózg do niego dopisze."""
    text = (STAGING / "deploy.sh").read_text(encoding="utf-8")
    body = text[text.index("restore_if_empty() {") : text.index("wait_primary() {")]
    restore = body.index("--stanza=goatcash restore")
    assert body.index(": > .brain-blocked") < restore
    assert body.index("--profile brain stop brain") < restore


def test_two_runs_do_not_overlap(server: Server) -> None:
    if shutil.which("flock") is None:
        pytest.skip("brak flock (macOS)")
    script = server.dir / "brain-up.sh"
    script.write_text(script.read_text("utf-8").replace("-w 60", "-w 0"), encoding="utf-8")
    with (server.dir / ".brain-lock").open("w") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        done = server.up()
    assert done.returncode == 1
    assert "już działa" in done.stdout
    assert not server.log


def test_switched_off_brain_stays_off_after_every_deploy(server: Server) -> None:
    """Zwykłe `stop` działa tylko do następnego wdrożenia (recenzja startu mózgu, uwaga 1)."""
    server.up(OLD)
    (server.dir / ".brain-off").touch()
    for tag in (OLD, NEW):
        done = server.up(tag)
        assert done.returncode == 0, done.stdout + done.stderr
        assert "::notice title=Mózg AI wyłączony::" in done.stdout
        assert server.log == [f"{tag} compose --profile brain stop brain brain-news"]
    assert server.state(".brain-tag") == OLD  # nowy obraz niczego nie zapisał
    (server.dir / ".brain-off").unlink()
    server.says(OLD, "replay", f"ZGODNY\nostatnia suma {SUM}\n")
    assert server.up().returncode == 0
    assert server.did("replay")[0].startswith(OLD)
    assert server.did(" up ")


@pytest.mark.parametrize("code", [0, 1])
def test_switch_off_during_the_start_still_stops(server: Server, code: int) -> None:
    server.says(NEW, "up", "", code)
    (server.fake / f"{NEW}.up.wylacz").touch()
    assert server.up().returncode == 0
    assert server.log[-1].endswith(" stop brain brain-news")


def test_switch_off_during_the_check_prevents_the_start(server: Server) -> None:
    (server.fake / f"{NEW}.replay.wylacz").touch()
    assert server.up().returncode == 0
    assert not server.did(" up ")
    assert server.state(".brain-tag") is None


def test_failed_stop_of_a_switched_off_brain_is_an_error(server: Server) -> None:
    (server.dir / ".brain-off").touch()
    server.says(NEW, "stop", "", 1)
    assert server.up().returncode != 0


def test_failed_start_is_an_error(server: Server) -> None:
    server.says(NEW, "up", "", 1)
    assert server.up().returncode == 1


def test_news_analyst_starts_only_when_the_new_image_says_so(server: Server) -> None:
    server.says(NEW, "news", "analiza newsów gotowa\n")
    done = server.up()
    assert done.returncode == 0, done.stdout + done.stderr
    assert "newsy: analityk działa" in done.stdout
    assert server.log[-3:] == [
        f"{NEW} compose --profile brain run --rm --no-deps -T brain-news timeout 120 "
        "python -m goatcash.brain news --check",
        f"konto news {NEW}",
        f"{NEW} compose --profile brain up -d --no-deps --wait --wait-timeout 180 brain-news",
    ]


@pytest.mark.parametrize("broken", ["news", "newsup", "konto.news"])
def test_broken_news_analyst_never_fails_the_brain(server: Server, broken: str) -> None:
    server.says(NEW, "news", "analiza newsów gotowa\n")
    if broken == "konto.news":
        (server.fake / "konto.news.kod").write_text("1", encoding="utf-8")
    else:
        server.says(NEW, broken, "", 1)
    done = server.up()
    assert done.returncode == 0, done.stdout + done.stderr
    assert "::warning title=Analityk newsów nie działa::" in done.stdout
    assert "newsy: analityk działa" not in done.stdout
    assert bool(server.did(" up -d --no-deps --wait --wait-timeout 180 ")) == (broken == "newsup")
    assert server.state(".brain-tag") == NEW


def test_switch_off_while_the_news_analyst_starts_stops_both(server: Server) -> None:
    server.says(NEW, "news", "analiza newsów gotowa\n")
    (server.fake / f"{NEW}.newsup.wylacz").touch()
    assert server.up().returncode == 0
    assert server.log[-1].endswith(" stop brain brain-news")


@pytest.mark.parametrize(
    ("what", "text", "code"),
    [
        ("detector", "bez zaliczonego pomiaru\n", 5),
        ("replay", "NIEZGODNY: wpis 3\n", 1),
        ("up", "", 1),
        ("news", "", 124),
    ],
)
def test_old_news_analyst_never_outlives_a_deploy(
    server: Server, what: str, text: str, code: int
) -> None:
    """Stary analityk płaciłby według starego budżetu przy każdym wcześniejszym wyjściu skryptu."""
    server.says(NEW, "news", "analiza newsów gotowa\n")
    server.says(NEW, what, text, code)
    server.up()
    assert server.log[0] == f"{NEW} compose --profile brain rm -sf brain-news"
    assert not server.did(" up -d --no-deps --wait --wait-timeout 180 ")
