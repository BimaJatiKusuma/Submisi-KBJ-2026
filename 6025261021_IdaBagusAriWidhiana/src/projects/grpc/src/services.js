import { status } from '@grpc/grpc-js';
import {
  getLecturersFlat,
  getLecturerByIdFlat,
  getLecturersNested,
  getLecturerByIdNested,
} from './db.js';

export const lecturerServiceHandlers = {
  async GetLecturersFlat(call, callback) {
    try {
      const limit = Math.max(1, call.request.limit || 100);
      const offset = Math.max(0, call.request.offset || 0);
      const data = await getLecturersFlat(limit, offset);
      callback(null, {
        data,
        total: data.length,
      });
    } catch (err) {
      console.error('gRPC GetLecturersFlat error:', err);
      callback({
        code: status.INTERNAL,
        details: 'Internal Server Error',
      });
    }
  },

  async GetLecturerByIdFlat(call, callback) {
    try {
      const { id } = call.request;
      const lecturer = await getLecturerByIdFlat(id);
      if (!lecturer) {
        return callback({
          code: status.NOT_FOUND,
          details: 'Lecturer not found',
        });
      }
      callback(null, lecturer);
    } catch (err) {
      console.error('gRPC GetLecturerByIdFlat error:', err);
      callback({
        code: status.INTERNAL,
        details: 'Internal Server Error',
      });
    }
  },

  async GetLecturersNested(call, callback) {
    try {
      const limit = Math.max(1, call.request.limit || 100);
      const offset = Math.max(0, call.request.offset || 0);
      const data = await getLecturersNested(limit, offset);
      callback(null, {
        data,
        total: data.length,
      });
    } catch (err) {
      console.error('gRPC GetLecturersNested error:', err);
      callback({
        code: status.INTERNAL,
        details: 'Internal Server Error',
      });
    }
  },

  async GetLecturerByIdNested(call, callback) {
    try {
      const { id } = call.request;
      const lecturer = await getLecturerByIdNested(id);
      if (!lecturer) {
        return callback({
          code: status.NOT_FOUND,
          details: 'Lecturer not found',
        });
      }
      callback(null, lecturer);
    } catch (err) {
      console.error('gRPC GetLecturerByIdNested error:', err);
      callback({
        code: status.INTERNAL,
        details: 'Internal Server Error',
      });
    }
  },
};
