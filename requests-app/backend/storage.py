"""Small conditional-write store. No table indexes containing guest data."""
from __future__ import annotations

import json
import os
import secrets


class Conflict(Exception):
    """Another writer committed first."""


class Full(Exception):
    """Leave space for status, moderation and delivery markers in every item."""


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


class Dynamo:
    def __init__(self):
        import boto3
        self.ddb = boto3.client('dynamodb')
        self.table = os.environ['TABLE_NAME']

    @staticmethod
    def _decode(row):
        return (json.loads(row['payload']['S']), row['version']['S']) if row else (None, None)

    def get(self, key):
        result = self.ddb.get_item(TableName=self.table, Key={'pk': {'S': key}}, ConsistentRead=True)
        return self._decode(result.get('Item'))

    def pages(self):
        paginator = self.ddb.get_paginator('scan')
        for batch in paginator.paginate(TableName=self.table, ConsistentRead=True,
                FilterExpression='begins_with(pk,:page)', ExpressionAttributeValues={':page': {'S':'page:'}}):
            for row in batch['Items']:
                yield self._decode(row)

    def put(self, key, value, ttl, version=None):
        data = encode(value)
        if len(data.encode()) > 397000:
            raise Full
        new = secrets.token_hex(16)
        expected = {'ConditionExpression': 'attribute_not_exists(pk)'}
        if version:
            expected = {'ConditionExpression':'#v = :old',
                        'ExpressionAttributeNames':{'#v':'version'},
                        'ExpressionAttributeValues':{':old':{'S':version}}}
        try:
            self.ddb.put_item(TableName=self.table, Item={'pk':{'S':key}, 'payload':{'S':data},
                              'version':{'S':new},'ttl':{'N':str(int(ttl))}}, **expected)
        except self.ddb.exceptions.ConditionalCheckFailedException as exc:
            raise Conflict from exc
        return new

    def delete(self, key, version):
        try:
            self.ddb.delete_item(TableName=self.table,Key={'pk':{'S':key}},
                ConditionExpression='#v = :old',ExpressionAttributeNames={'#v':'version'},
                ExpressionAttributeValues={':old':{'S':version}})
        except self.ddb.exceptions.ConditionalCheckFailedException as exc:
            raise Conflict from exc

    def count(self, key, ttl):
        row = self.ddb.update_item(TableName=self.table,Key={'pk':{'S':key}},
              UpdateExpression='SET #t=:ttl ADD hits :one', ExpressionAttributeNames={'#t':'ttl'},
              ExpressionAttributeValues={':ttl':{'N':str(int(ttl))},':one':{'N':'1'}},
              ReturnValues='UPDATED_NEW')
        return int(row['Attributes']['hits']['N'])
