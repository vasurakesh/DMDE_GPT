# Administration

Run commands in the installation directory, such as `/opt/dmdegpt-0.1.0`.

## Accounts and roles

Add people under Administration, Users. They choose their own password at the first sign-in.
Five wrong passwords lock an account for 15 minutes; an administrator can unlock it sooner.
Only a Super Administrator can create or change administrators, and the last one cannot be
removed. Nobody, whatever their role, can open another person's chats in the application.
Someone with root access to the server can read the database, so protect that access.

To add a Super Administrator from the console, for example after losing the password:

```sh
sudo docker compose exec web python manage.py create_super_admin NAME
```

## Models

- **Answers at the same time** is how many requests the engine gets at once. Others wait in line.
  For Ollama, keep it equal to `OLLAMA_NUM_PARALLEL` in `.env`.
- **Context size** decides how much of a conversation the model can read, and how much memory it
  needs. With Ollama the memory is multiplied by the number of parallel answers.
- A model that was used cannot be removed, because old answers refer to it. Turn it off instead.

## Settings

Edit `.env`, then run `sudo ./install.sh`. The file explains each setting.

## Backup and restore

```sh
sudo ./backup.sh /mnt/backup-disk
sudo ./restore.sh /mnt/backup-disk/dmdegpt-20270101-020000.tar.gz --yes
```

A backup holds every conversation and all keys, so store it encrypted on another machine. Model
files are not included. For a nightly backup, add this to root's crontab:

```
0 2 * * * /opt/dmdegpt-0.1.0/backup.sh /mnt/backup-disk
```

## Upgrading

1. Make a backup.
2. Unpack the new bundle next to the old one.
3. Copy `.env`, `secrets/`, `certs/` and `models/` from the old directory to the new one.
4. Run `sudo ./install.sh` there. Data stays in Docker volumes and is migrated.

To go back, restore the backup with the old version's `restore.sh`.

## Audit log

Sign-ins, account and model changes, and the fact that a question was asked are recorded, but
never what was written. The application's database role can only add entries. Each entry contains
a hash of the one before it, and the scheduler checks the chain every day and logs an error if it
is broken. To check now, or to export:

```sh
sudo docker compose exec web python manage.py audit_verify
sudo docker compose exec -T web python manage.py audit_export > audit.jsonl
```

Someone with full control of the database could rebuild the whole chain. To rule that out, keep
the last hash that `audit_verify` prints on another system from time to time.

## When something is wrong

`sudo docker compose ps` shows which service is unhealthy, and
`sudo docker compose logs --tail 100 SERVICE` shows why. Services restart by themselves after a
crash and after the server restarts. An answer that was being written then starts again.

| What you see | Likely cause |
|---|---|
| "The AI model does not respond" | Ollama is loading or out of memory: see its logs |
| A model stays "Not available" | The name on the model server is not the installed name |
| Answers are cut off at the end | Raise "Longest answer" for the model |
| "Its oldest messages were left out" | Raise the context size if memory allows |
| Sign-in fails with status 400 | The address is not `DMDEGPT_HOSTNAME`: change it in `.env` |
