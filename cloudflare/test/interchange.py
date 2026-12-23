"""Create a synthetic ZIP for offline Python / Worker compatibility checks."""
from pathlib import Path
import io

from test.test_client import ClientTests
from client.contribute import make_report


def create():
    sample = ClientTests()
    sample.setUp()
    try:
        path=Path("scratch/synthetic.zip")
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(make_report(io.StringIO(sample.tsv), sample.meta))
        print("Synthetic research ZIP",path.stat().st_size,"bytes")
    finally:
        sample.doCleanups()


if __name__=="__main__":
    create()
