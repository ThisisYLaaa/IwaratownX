from util import key_verification
from ui import main
def s() -> None:
    if key_verification(): main()
if __name__ == "__main__": s()