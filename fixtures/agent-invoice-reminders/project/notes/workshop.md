# Workshop: invoice reminders

What we agreed on the second day of the workshop.

## The problem

Every Monday I go through the unpaid invoices by hand and write to each customer.
It takes the whole morning, and I forget some.

## What the agent does

- It finds the invoices that are past their due date and not paid.
- It drafts a short, polite reminder for each one. I read them before anything goes out.
- It puts the reminders in an outbox. I send the outbox myself.

## Decisions

- The agent needs only the invoice number, the amount, the due date and the customer's name.
- No customer gets more than three reminders for one invoice. After the third, I call them.
- Nothing is sent by the agent itself.
