# How elements fit together

A screen is built like boxes inside boxes:

```
Window                      the frame on the screen, holds ONE thing
└─ Column, Row or Grid      a layout, holds MANY things and lines them up
   ├─ Text
   ├─ Text field
   └─ Button
```

So the order to think in is: **window**, then **layout**, then **elements**.

## Which layout?

| Layout | Use it when | Example |
|---|---|---|
| **Column** | Things go below each other | A title, then a list, then a button |
| **Row** | Things go next to each other | Cancel and Save |
| **Grid** | Names and fields have to line up | A form |

Layouts go inside each other: a Column with a Text field and, below it, a Row of two Buttons.

## Example: a small form

Start with **Blank**, then click these on the left, one after the other:

| Click | What happens |
|---|---|
| **Grid** | A window is made for it, the grid goes in |
| **Text** | First cell of the grid. Change its text to "Name" |
| **Text field** | The cell next to it |
| **Text** | Next line. Change it to "Email" |
| **Text field** | Next to "Email" |
| **Button** | Next line. Change it to "Save" |

```
Window
└─ Grid
   ├─ "Name"      [ text field ]
   ├─ "Email"     [ text field ]
   └─ [ Save ]
```

## Where will it go?

The line under the search field says it, for example **Goes into: Grid**. It depends on what you have selected: select
another element to add somewhere else. The **Layers** panel (the second button on the far left) shows the whole tree.

You do not have to make the window or a column yourself, Aakaar adds them when they are needed.

## Why is something grey?

It can not be added where you are. Point at it to read why:

- **List row** goes in a **List** or a **Settings group**, add one of those first.
- **Header bar** is the bar at the top of a window, a window has only one.
