# Two tasks that end in one Numbers table

We built two tasks: invoice reconciliation and quarterly fund update. Both are real private-equity back-office work. Both end in one Numbers table, so one export and one grader core serve both.

**Considered options**
- KYC checklist in Reminders. We did not choose it. Realistic client files are difficult to make, and a grader for reminders is less exact.

**Design choices**
- A seeded generator makes the files and the answer key together, so they always agree.
- Invoice: the seed changes the invoices, vendors, PDF layout and which 3 to 5 ledger rows are wrong.
- Fund update: the seed changes the fund emails, and one email corrects another.

**Email for the fund update task.** We use AgentMail. Each VM slot has one AgentMail inbox. Before each episode, `mail.py` deletes the old messages and sends the instance's fund emails to the inbox. Mail in the golden VM reads the inbox over IMAP. The inbox is added to Mail once, when the golden VM is built.

**Considered options**
- A personal mailbox (for example iCloud) over IMAP. It needs an Apple ID password in the VM, and each customer needs a mailbox of their own.
- Fund notices as files, opened in Preview. This removes the email account, but the agent does not use Mail.

**Trade-off.** Two tasks in one app give less app variety. AgentMail needs an API key, and delivery to Mail takes time.

**Open item.** `mail.py` is not built yet, so a real fund update episode is masked. The spike must measure how fast Mail shows a new message, and whether a sender display name is kept.
