from odoo import models


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _get_move_lines_to_report(self):
        lines = super()._get_move_lines_to_report()
        groups = lines._get_variant_groups()
        return lines.filtered(lambda line: line == groups[line][:1])
