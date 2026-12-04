# Noon OS — One-Time Setup (Windows + WSL2)

Do these steps yourself, once, before the first Claude Code session.

## 1. WSL2 and Ubuntu

In PowerShell (as Administrator):

```
wsl --install -d Ubuntu-24.04
wsl --update
```

Reboot if asked, open Ubuntu, create your Linux user.

Give WSL2 enough memory. Create `C:\Users\<you>\.wslconfig`:

```
[wsl2]
memory=12GB
processors=6
swap=8GB
```

Then `wsl --shutdown` and reopen Ubuntu. Adjust to your PC: leave Windows at least 4 GB.

## 2. Docker

Install Docker Desktop for Windows, enable "Use the WSL 2 based engine" and
WSL integration for Ubuntu-24.04. Check inside Ubuntu:

```
docker run --rm hello-world
```

## 3. Base tools inside Ubuntu

```
sudo apt update
sudo apt install -y git git-lfs python3 python3-pip pipx curl unzip
pipx install reuse
git lfs install
```

## 4. Claude Code inside Ubuntu

Install Claude Code inside WSL2 (not Windows) using the current instructions at
https://docs.claude.com (Claude Code > Getting started). Run `claude` once to sign in.

## 5. GitHub repo

1. In the RuqoomTech GitHub org, create an empty public repo `noon-os`
   (no README, no license; Claude Code adds them in task 0.1).
2. Clone it inside the Linux filesystem, never under /mnt/c:

```
mkdir -p ~/src && cd ~/src
git clone git@github.com:<ruqoomtech-org>/noon-os.git
cd noon-os
```

3. Copy everything from this starter kit into the repo root
   (CLAUDE.md, KICKOFF.md, SETUP.md, README.md, docs/, assets/).
4. First commit:

```
git add -A
git commit -m "chore: add Noon OS starter kit"
git push
```

## 6. Private folder (never committed)

```
mkdir -p ~/noon-private/stock ~/noon-private/samsung-kernel
```

Stock firmware, boot images and Samsung's kernel source live here.

## 7. Phone prep (when you reach task 0.5)

- Download the latest stock firmware for SM-A217F for your region
  (e.g. with Samfirm-style tools or Frija) and keep a full copy.
- Back up anything on the phone you care about. Unlocking the bootloader wipes it.
- Install Samsung USB drivers and Odin on Windows.

## 8. Start

```
cd ~/src/noon-os
claude
```

Paste Prompt 0 from KICKOFF.md.
