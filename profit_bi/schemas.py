from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

Aggregation = Literal["sum", "count", "average", "max", "min"]
KPIFormat = Literal["currency", "number", "percentage"]
ChartType = Literal["line", "bar", "area", "pie", "scatter"]
ChartAggregation = Literal["sum", "count", "average", "max", "min"]


class APIModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="ignore",
    )


class BrandColors(APIModel):
    primary: str = "#4F46E5"
    secondary: str = "#06B6D4"


class KPIConfig(APIModel):
    title: str
    metric_column: str
    aggregation: Aggregation = "sum"
    format: KPIFormat = "number"
    # true = conta todas as linhas; false = conta valores não nulos da coluna
    count_rows: bool = False


class ChartConfig(APIModel):
    title: str
    type: ChartType = "bar"
    x_axis_column: str
    y_axis_column: str
    y_aggregation: ChartAggregation = "sum"
    description: str | None = None


class FilterConfig(APIModel):
    column_name: str
    label: str
    type: Literal["select"] = "select"


class DashboardLayout(APIModel):
    business_type: str | None = None
    kpis: list[KPIConfig] = Field(default_factory=list)
    charts: list[ChartConfig] = Field(default_factory=list)
    filters: list[FilterConfig] = Field(default_factory=list)
    brand_colors: BrandColors = Field(default_factory=BrandColors)
