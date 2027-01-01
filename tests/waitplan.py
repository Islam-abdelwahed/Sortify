"""For the older tests: a rebuild of the plan is waited for, with the window's event loop running."""
import time
import pages.sort as SP
def install(A, app):
    real = SP.SortPage.replan
    def replan(self, then=None):
        real(self, then)
        while self.plan_job is not None:
            app.processEvents(); time.sleep(0.002)
    SP.SortPage.replan = replan
