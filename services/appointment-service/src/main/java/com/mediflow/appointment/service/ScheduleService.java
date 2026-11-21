package com.mediflow.appointment.service;

import com.mediflow.appointment.dto.Dtos.CreateScheduleRequest;
import com.mediflow.appointment.entity.Schedule;
import com.mediflow.appointment.repository.ScheduleRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDate;
import java.util.List;

/** 排班管理服务：创建号源、按科室日期查询 */
@Service
public class ScheduleService {

    private final ScheduleRepository scheduleRepo;
    private final StockService stockService;

    public ScheduleService(ScheduleRepository scheduleRepo, StockService stockService) {
        this.scheduleRepo = scheduleRepo;
        this.stockService = stockService;
    }

    /** 创建排班：写入数据库，并把库存同步到 Redis */
    @Transactional
    public Schedule create(CreateScheduleRequest req) {
        Schedule s = new Schedule();
        s.setDoctorName(req.doctorName());
        s.setDepartment(req.department());
        s.setScheduleDate(req.scheduleDate());
        s.setTimeSlot(req.timeSlot());
        s.setTotalQuota(req.totalQuota());
        s.setRemainingQuota(req.totalQuota());   // 新建时剩余 = 总数
        Schedule saved = scheduleRepo.save(s);
        stockService.init(saved.getId(), saved.getRemainingQuota(), null);
        return saved;
    }

    /** 按科室和日期查询号源（分诊 Agent 推荐科室后会调用此接口） */
    public List<Schedule> list(String department, LocalDate date) {
        return scheduleRepo.findByDepartmentAndScheduleDate(department, date);
    }
}