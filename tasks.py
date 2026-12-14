"""Longer jobs that run on their own while the user carries on."""
import threading
import uuid

LIMIT = 2
INSTRUCTIONS = """You are doing this job alone in the background. The user is not watching, so do not ask questions: make sensible choices and state them in your result. Save any long document as a .md file in the reports folder inside your working folder. Finish with a short spoken-style summary whose first sentence says what you achieved. If something was blocked or failed, say so plainly.

The job: """


class Tasks:
    def __init__(self, make_brain, emit, on_finish):
        self.make_brain, self.emit, self.on_finish = make_brain, emit, on_finish
        self.running, self.lock = {}, threading.RLock()

    def start(self, goal: str) -> str:
        goal = goal.strip()
        if not goal:
            return "The task needs a goal."
        with self.lock:
            if len(self.running) >= LIMIT:
                return f"{LIMIT} tasks are already running. Wait for one to finish."
            task_id = uuid.uuid4().hex[:8]
            task = self.running[task_id] = {"id": task_id, "goal": goal, "text": "", "step": "Starting"}
            task["brain"] = self.make_brain(lambda event: self._event(task, event))
        threading.Thread(target=self._begin, args=(task,), daemon=True).start()
        self._changed()
        return "Started in the background."

    def _begin(self, task):
        try:
            task["brain"].start()
            task["brain"].say(INSTRUCTIONS + task["goal"])
        except Exception as error:
            self._finish(task, f"It could not start: {error}", False)

    def _event(self, task, event):
        kind = event["type"]
        if kind == "text":
            task["text"] += event["text"]
        elif kind == "tool":
            task["text"], task["step"] = "", event["name"]  # only the words after the last step are the result
            self._changed()
        elif kind == "approval":
            self.emit({**event, "service": f"{event['service']} (background task: {task['goal'][:80]})"})
        elif kind == "approval_done":
            self.emit(event)
        elif kind in ("done", "error"):
            problem = event.get("error") or (event.get("text") if kind == "error" else None)
            result = problem or task["text"].strip() or "It finished without a summary."
            # Leave the brain's own thread before stopping it.
            threading.Thread(target=self._finish, args=(task, result, not problem), daemon=True).start()

    def _finish(self, task, result, ok):
        with self.lock:
            if self.running.pop(task["id"], None) is None:
                return
        task["brain"].stop()
        self._changed()
        self.on_finish(task["goal"], result, ok)

    def stop(self, task_id: str) -> bool:
        with self.lock:
            task = self.running.pop(task_id, None)
        if not task:
            return False
        for card in task["brain"].snapshot()["approvals"]:
            self.emit({"type": "approval_done", "id": card["id"], "allowed": False})
        task["brain"].stop()
        self._changed()
        return True

    def stop_all(self):
        for task_id in list(self.running):
            self.stop(task_id)

    def answer(self, request_id, allow) -> bool:
        return any(task["brain"].answer(request_id, allow) for task in list(self.running.values()))

    def approvals(self) -> list:
        return [{**card, "service": f"{card['service']} (background task: {task['goal'][:80]})"}
                for task in list(self.running.values()) for card in task["brain"].snapshot()["approvals"]]

    def summary(self) -> list:
        return [{k: task[k] for k in ("id", "goal", "step")} for task in list(self.running.values())]

    def _changed(self):
        self.emit({"type": "tasks", "items": self.summary()})
