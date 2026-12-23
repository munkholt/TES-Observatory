# Single-player Observatory view for WTP's Domestic Advisor. Python 2.4.
from CvPythonExtensions import *
import CvUtil
import CvScreenEnums


def records(data):
    lines = data.splitlines()
    fields = lines[0].split(u"\t")
    return [dict(zip(fields, line.split(u"\t"))) for line in lines[1:]]


def display(s):
    return s.replace(u"<", u"(").replace(u">", u")")


def nonzero(row, keys):
    for k in keys:
        if row[k] and row[k] != u"0":
            return True
    return False


# Each entry has a heading, field and relative width.
PAGES = (
    ("Colonies", "city", "Productive workers are estimated. Value uses fixed reference prices.",
     (("Pop","population",6), ("Active","active",8), ("Idle exp.","idle_experts",9),
      ("Vacant","open_slots",8), ("Stored","storage",8), ("Limit","capacity",7),
      ("Food","food",7), ("Net food","food_net",9), ("Value","value",9))),
    ("Shortages", "yield", "Gap is missing input now. Blocked is lost raw output. Inbound is cargo on a mission here.",
     (("Good","item",19), ("Stock","stock",8), ("Made","gross",8), ("Used","use",8),
      ("Gap","gap",7), ("Blocked","blocked",10), ("Inbound","inbound",10))),
    ("Jobs", "jobs", "Idle experts and vacant indoor jobs. Recipes sharing a workshop share its slots.",
     (("Expert or workplace","item",25), ("Idle experts","idle_experts",14),
      ("Working","filled",10), ("Seats","seats",9), ("Vacant","open_slots",9))),
    ("Goods", "yield", "Current assignments, before cargo transfers, domestic sales and overflow.",
     (("Good","item",19), ("Stock","stock",8), ("Made","gross",8), ("Used","use",8),
      ("Net","net",7), ("Reserve","reserve",10), ("Inbound","inbound",10))),
    ("Flows", "yield", "Transfers and use during the sample. Sold combines threshold sales and paid overflow.",
     (("Good","item",17), ("Passes","passes",8), ("In","arrivals",6), ("Out","departures",6),
      ("Used","consumed",8), ("Market","market",9), ("Sold","overflow_sale",8), ("Waste","waste",8))),
    ("Fleet & AI", "fleet", "Occupied cargo slots include passengers. Timings cover staff assignment and route planning only.",
     (("Used","filled",9), ("Slots","seats",9), ("Staff calls","staff_calls",13),
      ("Staff us","staff_us",14), ("Route calls","route_calls",13), ("Route us","route_us",14)))
)


# Secondary views keep the original Flows page available on older DLLs.
FLOWS = (
    ("All flows", PAGES[4][2], PAGES[4][3]),
    ("Warehouse", "Warehouse goods only. Other is the remaining change, including building and equipment costs.",
     (("Good","item",15), ("Open","opening_stock",6), ("Made","produced",6),
      ("In","arrivals",5), ("Out","departures",5), ("Used","consumed",6), ("Sold","sold",6),
      ("Waste","waste",7), ("End","closing_stock",6), ("Other","residual",7))),
    ("Sales", "Warehouse goods. Market, threshold and forced sale quantities are followed by their gold proceeds.",
     (("Good","item",15), ("Market","market",8), ("Gold","market_gold",7),
      ("Threshold","clearance_sale",11), ("Gold","clearance_gold",7),
      ("Forced","forced_sale",8), ("Gold","forced_gold",7), ("Waste","waste",7))),
    ("Freight", "Warehouse goods. Pickups are new route loads for this town. Only arrivals add stock.",
     (("Good","item",15), ("Inbound at start","opening_inbound",16), ("Pickups","route_dispatch",9),
      ("Arrivals","arrivals",9), ("Departures","departures",12)))
)


def warehouse_rows(rows, view):
    result = []
    for r in rows:
        if r["kind"] != "yield" or not r.get("closing_stock"):
            continue
        if view == 1:
            if not nonzero(r, ("opening_stock","closing_stock","produced","arrivals","departures",
                               "consumed","market","overflow_sale","waste","residual")):
                continue
            r = dict(r)
            r["sold"] = u"%d" % (int(r["market"]) + int(r["overflow_sale"]))
            if r["residual"] and int(r["residual"]) > 0:
                r["residual"] = u"+" + r["residual"]
        elif view == 2 and not nonzero(r, ("market","overflow_sale","waste")):
            continue
        elif view == 3 and not nonzero(r, ("opening_inbound","route_dispatch","arrivals","departures")):
            continue
        result.append(r)
    return result


def page_rows(rows, page):
    result = []
    for r in rows:
        kind = r["kind"]
        if page == 2:
            if kind == "expert" or (kind == "facility" and int(r["open_slots"]) > 0):
                result.append(r)
            continue
        if kind != PAGES[page][1]:
            continue
        if page == 1 and not nonzero(r, ("gap","blocked")):
            continue
        if page == 3 and not nonzero(r, ("stock","gross","use","net","reserve","inbound","gap","blocked","importing","exporting")):
            continue
        if page == 4 and not nonzero(r, ("arrivals","departures","consumed","market","overflow_sale","waste")):
            continue
        result.append(r)
    return result


class Economy:
    def __init__(self, advisor, game):
        self.screen = CyGInterfaceScreen("DomesticAdvisor", CvScreenEnums.DOMESTIC_ADVISOR)
        self.width = advisor.nScreenWidth
        self.height = advisor.nScreenHeight
        self.game = game
        self.allPlayers = False
        self.pages = PAGES
        self.canObserve = hasattr(game, "observerRun") and not game.isGameMultiPlayer()
        self.observerMenu = False
        self.runLengths = (5, 10, 20, 50, 100, 200)
        self.runTurns = 20
        self.seeded = self.canObserve and hasattr(game, "startObserver")
        self.seeds = (0, 421, 1492, 1701)
        self.seed = 0
        self.trace = 0
        self.towns = [(-1, u"Off")]
        self.flow = 0
        self.page = 0
        self.offset = 0
        self.widgets = []
        self.rows = records(game.economyReport(0, False))
        if self.seeded:
            for row in self.rows:
                if row["kind"] == "city":
                    self.towns.append((int(row["city_id"]), display(row["city"][:28])))
        window = advisor.StateWindow[advisor.CurrentState]
        if window != None:
            window.hide()
        else:
            self.screen.hide(advisor.StatePages[advisor.CurrentState][advisor.CurrentPage] + "ListBackground")
        self.draw()

    def close(self):
        for name in self.widgets:
            self.screen.deleteWidget(name)
        self.widgets = []

    def button(self, action, text, x, y, selected=False):
        name = "TESButton" + str(action)
        self.widgets.append(name)
        if selected:
            text = u"<color=255,215,100,255>" + text + u"</color>"
        self.screen.setText(name, "Background", u"<font=2b>" + text + u"</font>",
            CvUtil.FONT_CENTER_JUSTIFY, x, y, 0, FontTypes.TITLE_FONT,
            WidgetTypes.WIDGET_GENERAL, action, -1)

    def label(self, name, text, y):
        self.widgets.append(name)
        self.screen.setLabel(name, "Background", u"<font=2>" + display(text) + u"</font>",
            CvUtil.FONT_CENTER_JUSTIFY, self.width // 2, y, 0, FontTypes.TITLE_FONT,
            WidgetTypes.WIDGET_GENERAL, -1, -1)

    def drawObserver(self, message=u""):
        self.close()
        self.observerMenu = True
        w = self.width
        status = self.game.observerRun(0)
        self.button(19231, u"Back to Economy", w//7, 49)
        self.label("TESRunTitle", u"OBSERVATORY   /   1 RC1   /   Turn " + self.rows[0]["turn"], 49)
        self.label("TESRunControl", u"The AI will play your nation and advance this game. Normal autosaves may rotate.", 95)
        self.label("TESRunSave", u"Keep a manual save first. Reload that same save before testing another version.", 119)
        self.label("TESRunExport", u"TES Reports gets a new folder with every colony at the start, every 5 turns and at the end.", 154)
        self.label("TESRunStop", u"Press Ctrl+Shift+O on the map to finish early at your next turn.", 178)
        if status.startswith(u"Running"):
            self.button(19239, u"Finish at next turn", w//2, 272, True)
        else:
            for i in range(len(self.runLengths)):
                turns = self.runLengths[i]
                self.button(19232+i, u"%d turns" % turns, w*(i+1)//(len(self.runLengths)+1), 227, turns == self.runTurns)
            y = 277
            if self.seeded:
                for i in range(len(self.seeds)):
                    title = u"Current RNG"
                    if i:
                        title = u"Seed %d" % self.seeds[i]
                    self.button(19240+i, title, w*(i+1)//5, 264, self.seed == i)
                self.label("TESSeedHelp", u"A fixed seed changes future rolls in this run. Reload your manual save to resume play.", 293)
                self.label("TESTraceTown", u"Freight trace    " + self.towns[self.trace][1], 335)
                if len(self.towns) > 1:
                    self.button(19244, u"Previous town", w//5, 335)
                    self.button(19245, u"Next town", 4*w//5, 335)
                y = 383
            self.button(19238, u"Start %d AI turns" % self.runTurns, w//2, y, True)
        self.label("TESRunStatus", message or status, 427)

    def click(self, action):
        if self.canObserve and action == 19230:
            self.drawObserver()
            return True
        if self.observerMenu:
            if action == 19231:
                self.observerMenu = False
                self.draw()
            elif 19232 <= action < 19232 + len(self.runLengths):
                self.runTurns = self.runLengths[action-19232]
                self.drawObserver()
            elif self.seeded and 19240 <= action <= 19243:
                self.seed = action - 19240
                self.drawObserver()
            elif self.seeded and action in (19244, 19245):
                self.trace = (self.trace + (action - 19244)*2 - 1) % len(self.towns)
                self.drawObserver()
            elif action == 19238 or action == 19239:
                command = self.runTurns
                if action == 19239:
                    command = -1
                if self.seeded and command > 0:
                    result = self.game.startObserver(command, self.seeds[self.seed], self.towns[self.trace][0])
                else:
                    result = self.game.observerRun(command)
                if result == u"Started" or (command == -1 and result):
                    self.close()
                    self.screen.hideScreen()
                else:
                    self.drawObserver(result or u"Observer unavailable.")
            elif 0 <= action <= 102:
                return False
            return True
        if action == 19200:
            return False
        if action >= 19201 and action <= 19200 + len(self.pages):
            self.page = action - 19201
            self.offset = 0
        elif action == 19210:
            self.draw(self.game.economyReport(1, self.allPlayers))
            return True
        elif action == 19211:
            command = 2
            if self.rows[0]["recording"] == u"1":
                command = 3
            self.rows = records(self.game.economyReport(command, self.allPlayers))
            if command == 3 and self.rows[0]["recording"] == u"1":
                self.draw(u"Export failed. Still recording. Check space and try Stop again.")
                return True
            self.offset = 0
        elif action == 19212:
            self.allPlayers = not self.allPlayers
            self.rows = records(self.game.economyReport(0, self.allPlayers))
            self.offset = 0
        elif action == 19213:
            self.offset = max(0, self.offset - 80)
        elif action == 19214:
            self.offset += 80
        elif 19217 <= action < 19217 + len(FLOWS) and self.page == 4:
            self.flow = action - 19217
            self.offset = 0
        elif action >= 0 and action <= 102:
            return False
        else:
            return True
        self.draw()
        return True

    def draw(self, message=u""):
        self.close()
        screen = self.screen
        w = self.width
        bottom = self.height - 83
        meta = self.rows[0]
        width = 2 * (len(self.pages) + 2)
        if self.canObserve:
            width += 2
            self.button(19230, u"Observer", w*(width-3)//width, 49)
        self.button(19200, u"Back", w // width, 49)
        for i in range(len(self.pages)):
            self.button(19201+i, self.pages[i][0], w*(2*i+3)//width, 49, i == self.page)
        self.button(19210, u"Export TSV", w*(width-1)//width, 49, True)
        status = u"Turn " + meta["turn"]
        record = u"Start recording"
        if meta["start"]:
            status += u"    Sample " + meta["start"] + u" - " + meta["end"]
            record = u"New sample"
            if meta["recording"] == u"1":
                status += u"    Recording"
                record = u"Stop recording"
            else:
                status += u"    Stopped"
        else:
            status += u"    Snapshot only"
        self.button(19211, record, w//9, bottom-23)
        title, kind, hint, fields = self.pages[self.page]
        top = 76
        audit = self.page == 4 and meta["start"] and "opening_stock" in meta
        if audit:
            for i in range(len(FLOWS)):
                self.button(19217+i, FLOWS[i][0], w*(2*i+1)//(2*len(FLOWS)), top, i == self.flow)
            title, hint, fields = FLOWS[self.flow]
            top += 26
        scope = u"Show AI (spoilers)"
        if self.allPlayers:
            scope = u"Own colonies only"
            status += u"    All nations"
        self.button(19212, scope, w*8//9, bottom-23)
        cols = [("Nation","nation",13)]
        if kind != "fleet":
            cols.append(("Colony","city",17))
        cols.extend(fields)
        if audit and self.flow:
            data = warehouse_rows(self.rows, self.flow)
        else:
            data = page_rows(self.rows, self.page)
        if len(data) > 80:
            if self.offset > 0:
                self.button(19213, u"Prev", w//4, bottom-23)
            if self.offset + 80 < len(data):
                x = w*3//4
                self.button(19214, u"Next", x, bottom-23)
            status += u"    %d-%d / %d" % (self.offset+1, min(len(data),self.offset+80), len(data))
        if not data:
            if self.page == 4 and not meta["start"]:
                hint = u"Record saves your own economy locally every 5 turns and on stop."
            else:
                hint = u"No matching entries in this snapshot."
        self.label("TESStatus", status, bottom-23)
        self.label("TESHint", message or hint, bottom-49)
        name = "TESEconomyTable"
        self.widgets.append(name)
        screen.addTableControlGFC(name, len(cols), 10, top, w-20, bottom-52-top, False, False, 24, 24, TableStyles.TABLE_STYLE_STANDARD)
        total = sum([col[2] for col in cols])
        for i in range(len(cols)):
            screen.setTableColumnHeader(name, i, u"<font=2>" + cols[i][0] + u"</font>", (w-48)*cols[i][2]//total)
        for r in data[self.offset:self.offset+80]:
            line = screen.appendTableRow(name)
            for i in range(len(cols)):
                key = cols[i][1]
                value = display(r[key])
                if key in ("gap", "blocked", "waste", "idle_experts", "residual") and value and value != u"0" or key == "food_net" and value.startswith(u"-"):
                    value = u"<color=255,145,100,255>" + value + u"</color>"
                screen.setTableText(name, i, line, u"<font=2>" + value + u"</font>", "", WidgetTypes.WIDGET_GENERAL, -1, -1, CvUtil.FONT_LEFT_JUSTIFY)
