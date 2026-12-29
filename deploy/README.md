# Moving Mnfz to another provider

`setup.sh` puts the reader (mnfz.app), mnfz.tech and mnfz.org on one ordinary Linux server, from any company. Today they run on Modal and Cloudflare; nothing here touches those.

You need a server with Ubuntu or Debian, 2 processors, 4 GB of memory, 20 GB of disk, and ports 80 and 443 open.

## The move

1. **Copy the accounts, books and voices.** On the Mac that is signed in to Modal, in this repository:

   ```bash
   bash deploy/setup.sh export
   ```

   It only reads. The file it makes holds people's accounts and books: keep it private. Copy it to the server with `scp`.

2. **Set up the server.**

   ```bash
   git clone https://github.com/al-rayis/mnfz.git
   cd mnfz
   sudo bash deploy/setup.sh --data ../mnfz-data-….tar.gz
   ```

   It installs Docker, asks for the settings below, starts everything and checks that all the addresses answer on this server. People still use the old provider.

3. **Point the addresses at the server.** In Cloudflare, remove the six names from the Workers `mnfz-proxy`, `mnfz-org-site` and `mnfz-org-www`, then add an A record for each with the server's address, set to "DNS only". The script prints the list.

4. **Run `sudo bash deploy/setup.sh` again.** It sees that the addresses point here and gets real certificates.

Anything people save on the old provider after step 1 is not in the copy, so do steps 1 to 4 at a quiet time. To start with fresh data, repeat steps 1 and 2: the data already on the server is kept beside it as `deploy/data.before-…`.

## Settings

The script keeps them in `deploy/.env` on the server. They are never in this repository.

| Setting | What it is |
| :-- | :-- |
| `GOOGLE_CLIENT_ID` | The one used today. The addresses stay the same, so Google needs no change. |
| `CONTACT_TO` | Where the contact forms are sent. |
| `SMTP_URL`, `MAIL_FROM` | A mail account that sends them. Cloudflare's free sending stays behind with Cloudflare. |
| `JWT_SECRET`, `ADMIN_KEY` | Made for you. Put today's `JWT_SECRET` here to keep older sign-ins working. |
| `AZURE_…` | Optional Azure voices. |

## What the script cannot do

- Open the account with the new provider, pay for it, or create the server.
- Change the DNS records.
- Read the secrets back out of Modal.
- **Cloned voices.** Saved voices are copied, but speaking in them needs a graphics processor, which Modal lends by the second. On an ordinary server they stay silent. English and Arabic voices work.

## Updating and backing up

- Update: `git pull`, then `sudo bash deploy/setup.sh`.
- Back up: copy the `deploy/data` folder and `deploy/.env` somewhere private.
- Check a test machine: `bash deploy/check.sh`. GitHub runs the script and this check on an empty Linux machine whenever these files change (`.github/workflows/server.yml`).
