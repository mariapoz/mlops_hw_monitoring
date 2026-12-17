"""Скоринг уже собранного набора признаков заказа и покупателя."""
import mlflow.pyfunc
import numpy as np
import pandas as pd
from catboost import CatBoostClassifier


class FraudPyFuncModel(mlflow.pyfunc.PythonModel):
    def load_context(self, context):
        self.model = CatBoostClassifier()
        self.model.load_model(context.artifacts["catboost_model"])

    def predict(self, context, model_input: pd.DataFrame) -> np.ndarray:
        features = model_input.loc[:, self.model.feature_names_]
        return self.model.predict_proba(features)[:, 1]
