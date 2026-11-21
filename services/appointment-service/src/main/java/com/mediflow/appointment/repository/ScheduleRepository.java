package com.mediflow.appointment.repository;

import com.mediflow.appointment.entity.Schedule;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.time.LocalDate;
import java.util.List;

/**
 * 号源数据访问层。继承 JpaRepository 后，增删改查方法自动获得。
 */
public interface ScheduleRepository extends JpaRepository<Schedule, Long> {

    /** 按科室 + 日期查询号源（Spring Data 根据方法名自动生成 SQL） */
    List<Schedule> findByDepartmentAndScheduleDate(String department, LocalDate scheduleDate);

    /**
     * 数据库层条件扣减：仅当剩余号数 > 0 才减 1。
     * 返回受影响行数：1 = 成功，0 = 已无余量。
     * 这是防超卖的最终兜底：单条 UPDATE 语句在数据库里是原子的，
     * 即使 Redis 出了问题，数据库也不会被扣成负数。
     */
    @Modifying
    @Query("update Schedule s set s.remainingQuota = s.remainingQuota - 1 " +
            "where s.id = :id and s.remainingQuota > 0")
    int decrementQuota(@Param("id") Long id);

    /** 归还一个号（取消预约）。条件 remaining < total 防止归还超过总数 */
    @Modifying
    @Query("update Schedule s set s.remainingQuota = s.remainingQuota + 1 " +
            "where s.id = :id and s.remainingQuota < s.totalQuota")
    int incrementQuota(@Param("id") Long id);
}