"""Optional local provider schema validation (never deploys). Run with extracted ZIP path."""
import argparse, pathlib, shutil, subprocess, sys
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("directory",type=pathlib.Path)
args=parser.parse_args()
target=args.directory.resolve()
if not (target/"main.tf.json").is_file(): sys.exit("Expected an extracted main.tf.json")
if not shutil.which("terraform"): sys.exit("Install Terraform CLI first: https://developer.hashicorp.com/terraform/install")
for command in (["terraform","init","-backend=false","-input=false"],["terraform","validate","-no-color"]):
    subprocess.run(command,cwd=target,check=True,timeout=180)
