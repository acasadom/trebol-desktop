# 3. Python inside the shop

The shop has a price list that lives in Python: a function that reads a spreadsheet, a library, a database.
The app asks for it with a call, and the answer crosses as a value, with no server in between.

## Host functions

```python
from trebol_desktop import App

app = App("cog-and-chain", title="Cog & Chain")

@app.expose
def price_of(job, hours):
    return {"job": job, "total": rates[job] * float(hours)}

app.run()
```

In the app, `host/call` calls it by name and gives back what it returned:

```text
host: import %desktop.js
quote: host/call "price_of" ["tune-up" 2]
```

Values convert directly: `None`, `bool`, `int`, `float`, `str`, `list`, `tuple` and `dict` with `str` keys go
both ways, and anything else is a `TypeError`. A Python exception arrives in the app as a Trebol error, and its
traceback is printed on stderr.

A call runs on the window's thread, holding the GIL, so a slow one freezes the window. Give it a thread of its
own with `thread=True`: the window stays free, and the app waits for the answer as for any other.

```python
@app.expose(thread=True)
def month_report(month):
    return build_the_report(month)    # seconds of work; the window still answers
```

Each call gets a new daemon thread, so calls to it may finish in any order. Without `thread=True` calls run one
after another, which suits quick functions that touch shared state.

## Events from Python

Python can speak first. Any thread sends the app an event:

```python
app.emit("repair-done", {"order": 118})   # False once the window is gone
```

The app listens with `host/on`, which registers a function for the events of one name. It gives a number, and
`host/off` with that number stops the handler:

```text
id: host/on "repair-done" func [data] [status/text: reform ["Order" data/order "is ready"]]
host/off id
```

A task can instead wait with `host/next`, which gives each event as a map with `name` and `data`. The task
sleeps while it waits, with no polling:

```text
spawn [
    forever [
        event: host/next
        if event/name = "repair-done" [status/text: event/data/order]
    ]
]
```

No event is lost. One sent before the page is up waits in the host, and one nobody wants yet waits in the page,
in order, until a handler for its name registers or a `host/next` asks. A name that has handlers goes to them
and never to `host/next`.

`app.eval(js)` runs JavaScript in the page, also from any thread.
