import subprocess
import sys

def main():
    print("===================================================")
    print("  TRELLIS 3D Generator - Clean Installed Packages  ")
    print("===================================================")
    print()

    # Get list of installed packages via pip freeze
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "freeze"],
            capture_output=True,
            text=True,
            check=True
        )
    except Exception as e:
        print(f"[FAIL] Could not run pip freeze: {e}")
        return

    packages = []
    for line in result.stdout.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "@" in line:
            # Extract package name (the part before @)
            pkg = line.split("@")[0].strip()
            if pkg:
                packages.append(pkg)
        elif "==" in line:
            pkg = line.split("==")[0].strip()
            packages.append(pkg)
        elif "-e" in line:
            # editable install
            continue
        else:
            packages.append(line)

    if not packages:
        print("[INFO] No packages found to uninstall.")
        return

    print(f"[INFO] Found {len(packages)} packages to uninstall.")
    
    # Run pip uninstall -y
    try:
        print("[INFO] Uninstalling all packages...")
        subprocess.run(
            [sys.executable, "-m", "pip", "uninstall", "-y"] + packages,
            check=True
        )
        print("[OK] All packages uninstalled successfully.")
    except Exception as e:
        print(f"[FAIL] Error during uninstallation: {e}")

if __name__ == "__main__":
    main()
