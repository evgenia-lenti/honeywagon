# Invoice reminders

An agent that drafts friendly reminders for overdue invoices, so that Monday mornings
are not spent writing them by hand. The invoices and the customers are in
`invoices.db`, next to the agent.

## Use

```
pip install -r requirements.txt
python agent.py
```

The reminders land in the `outbox` table. Read them and send them yourself.
