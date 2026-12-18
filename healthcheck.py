import sys
import urllib.error
import urllib.request


def check_service():
    try:
        with urllib.request.urlopen("http://127.0.0.1:8080/health", timeout=2) as resp:
            if resp.status == 200:
                sys.exit(0)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        print(f"Health check failed: {e}")

    sys.exit(1)


if __name__ == "__main__":
    check_service()
