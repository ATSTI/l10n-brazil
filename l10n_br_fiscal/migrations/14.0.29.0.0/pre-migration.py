# Copyright 2026 Engenere.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging

from openupgradelib import openupgrade
from psycopg2 import sql

from odoo.addons.l10n_br_fiscal.constants.fiscal import (
    TAX_DOMAIN_ICMS_SN,
    TAX_DOMAIN_RTC,
)
from odoo.addons.l10n_br_fiscal.models.document_line_mixin_methods import (
    FISCAL_TAX_ID_FIELDS,
)

_logger = logging.getLogger(__name__)

NEW_COLUMN = "amount_rtc_not_included"
# a column that every table of the fiscal line mixin already has
MIXIN_COLUMN = "amount_tax_not_included"


def _get_fiscal_line_tables(cr):
    """Tables of the models that inherit the fiscal line mixin, whichever
    module they come from, with their columns."""
    openupgrade.logged_query(
        cr,
        """
        SELECT columns.table_name, array_agg(columns.column_name::text)
        FROM information_schema.columns columns
        JOIN information_schema.tables tables
            ON tables.table_schema = columns.table_schema
            AND tables.table_name = columns.table_name
        WHERE columns.table_schema = current_schema()
            AND tables.table_type = 'BASE TABLE'
        GROUP BY columns.table_name
        HAVING %s = ANY(array_agg(columns.column_name::text))
        ORDER BY columns.table_name
        """,
        (MIXIN_COLUMN,),
    )
    return {table: set(columns) for table, columns in cr.fetchall()}


def _amount_on_top_of_price(tax_domains, columns):
    """SQL of the taxes of these domains that a line charges on top of its
    price, by the tax group of each tax."""
    amounts = [sql.SQL("0")]
    for tax_domain in tax_domains:
        tax_id = f"{tax_domain}_tax_id"
        tax_value = f"{tax_domain}_value"
        if tax_id not in columns or tax_value not in columns:
            continue
        amounts.append(
            sql.SQL(
                """
                CASE
                    WHEN line.{tax_id} IN (SELECT id FROM tax_on_top)
                    THEN COALESCE(line.{tax_value}, 0)
                    ELSE 0
                END
                """
            ).format(
                tax_id=sql.Identifier(tax_id),
                tax_value=sql.Identifier(tax_value),
            )
        )
    return sql.SQL(" + ").join(amounts)


def _fill_new_column(cr, table, columns):
    """Fill the column with the IBS and the CBS that each existing line
    charged on top of its price.

    The amount comes from the line: its taxes on top of the price, less the
    ones of the other tax domains, leave none of the two, one of them or
    both. The tax groups of the IBS and of the CBS are not read, because they
    may have changed since the taxes of the line were computed.

    The other tax groups are read. If one of them changed too, what is left
    is none of the four amounts: the line keeps zero, which is the total its
    document had until now. Return the number of such lines.
    """
    other_tax_domains = [
        tax_field[: -len("_tax_id")]
        for tax_field in FISCAL_TAX_ID_FIELDS
        if tax_field[: -len("_tax_id")] not in (*TAX_DOMAIN_RTC, TAX_DOMAIN_ICMS_SN)
    ]
    openupgrade.logged_query(
        cr,
        sql.SQL(
            """
            WITH tax_on_top AS (
                SELECT tax.id
                FROM l10n_br_fiscal_tax tax
                JOIN l10n_br_fiscal_tax_group tax_group
                    ON tax_group.id = tax.tax_group_id
                -- in 14.0 withholdings are also in amount_tax_not_included
                WHERE tax_group.tax_include IS NOT TRUE
            ),
            line_share AS (
                SELECT
                    line.id,
                    COALESCE(line.ibs_value, 0) AS ibs,
                    COALESCE(line.cbs_value, 0) AS cbs,
                    COALESCE(line.{mixin_column}, 0) - ({others}) AS left_on_top
                FROM {table} line
                WHERE COALESCE(line.ibs_value, 0) <> 0
                    OR COALESCE(line.cbs_value, 0) <> 0
            ),
            line_amount AS (
                SELECT
                    line_share.id,
                    (
                        SELECT share.amount
                        FROM (
                            VALUES
                                (0),
                                (line_share.ibs),
                                (line_share.cbs),
                                (line_share.ibs + line_share.cbs)
                        ) AS share (amount)
                        WHERE ABS(line_share.left_on_top - share.amount) < 0.005
                        ORDER BY share.amount
                        LIMIT 1
                    ) AS amount
                FROM line_share
            ),
            filled AS (
                UPDATE {table} target
                SET {new_column} = COALESCE(line_amount.amount, 0)
                FROM line_amount
                WHERE target.id = line_amount.id
                RETURNING line_amount.amount IS NULL AS unexplained
            )
            SELECT count(*) FROM filled WHERE unexplained
            """
        ).format(
            table=sql.Identifier(table),
            new_column=sql.Identifier(NEW_COLUMN),
            mixin_column=sql.Identifier(MIXIN_COLUMN),
            others=_amount_on_top_of_price(other_tax_domains, columns),
        ),
    )
    return cr.fetchone()[0]


@openupgrade.migrate()
def migrate(env, version):
    """Create the column of the new stored amount of the fiscal lines and
    fill it from what each line already has, without computing taxes again."""
    for table, columns in _get_fiscal_line_tables(env.cr).items():
        if NEW_COLUMN in columns:
            continue
        openupgrade.logged_query(
            env.cr,
            sql.SQL("ALTER TABLE {table} ADD COLUMN {new_column} numeric").format(
                table=sql.Identifier(table),
                new_column=sql.Identifier(NEW_COLUMN),
            ),
        )
        if not {"ibs_value", "cbs_value"} <= columns:
            continue
        unexplained = _fill_new_column(env.cr, table, columns)
        if unexplained:
            _logger.warning(
                "l10n_br_fiscal: %(count)s lines of %(table)s have taxes on top "
                "of the price that their IBS and CBS do not explain. Their "
                "%(column)s was left as zero.",
                {"count": unexplained, "table": table, "column": NEW_COLUMN},
            )
